/* Room-position control. This does not generate body animation or foot poses. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(() => require('./room-navigation.js'), () => require('./route-gait-policy.js'));
  else root.ZoeRoomMotion = factory(() => root.ZoeRoomNavigation, () => root.ZoeRouteGaitPolicy);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (getNavigation, getGaitPolicy) {
  'use strict';
  const STEP = 1 / 120;
  const SPEEDS = Object.freeze({stroll:.075,walk:.12,brisk:.17,tiptoe:.06,run:.24,skip:.16});
  const ACCELERATION = .32;
  const TURN_RATE = 2.5;
  const EPS = 1e-9;
  const copy = v => JSON.parse(JSON.stringify(v));
  const clamp = (v,a,b) => Math.max(a,Math.min(b,v));
  const distance = (a,b) => Math.hypot(a.x-b.x,a.depth-b.depth);
  const angle = (a,b) => Math.atan2(b.x-a.x,a.depth-b.depth);
  const wrap = a => Math.atan2(Math.sin(a),Math.cos(a));
  const interpolate = (a,b,t) => ({x:a.x+(b.x-a.x)*t,depth:a.depth+(b.depth-a.depth)*t});
  function validPoint(p) {
    if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.depth)) throw new TypeError('Room position must be finite');
    return {x:p.x,depth:p.depth};
  }

  function createMotion(options = {}) {
    const nav = getNavigation();
    if (!nav || typeof nav.planRoute !== 'function') throw new TypeError('Room navigation module is required');
    const radius = options.radius === undefined ? .025 : options.radius;
    let position = validPoint(options.position || {x:.5,depth:.08});
    let obstacles = [];
    let obstacleKey = '';
    let path = [], next = 0, target = null, id = null, movementContext = null;
    let speed = 0, yaw = 0, velocity = {x:0,depth:0};
    let status = 'idle', reason = 'Ready', gait = 'walk', pace = 1;
    let accumulator = 0, clock = 0, events = [];

    function layout(input) {
      // Delegate schema and footprint checks to the planner before mutating state.
      nav.planRoute({start:position,goal:position,obstacles:input,radius});
      return input.map(o => ({id:o.id,x1:o.x1,depth1:o.depth1,x2:o.x2,depth2:o.depth2}))
        .sort((a,b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
    }
    obstacles = layout(options.obstacles || []);
    obstacleKey = JSON.stringify(obstacles);
    if (!nav.isPointClear(position,[],radius)) throw new TypeError('Initial footprint must fit inside the room');
    if (!nav.isPointClear(position,obstacles,radius)) { status='blocked';reason='Initial position overlaps a panel'; }

    function rounded(points) {
      if (points.length < 3) return points.map(p => ({...p}));
      const result = [{...points[0]}];
      for (let i=1;i<points.length-1;i++) {
        const a=points[i-1],b=points[i],c=points[i+1];
        const ab=distance(a,b),bc=distance(b,c);
        let trim=Math.min(.055,ab*.25,bc*.25), curve=null;
        // Round only if every chord retains the actual footprint clearance.
        for (let attempt=0;attempt<5 && trim>1e-5;attempt++,trim*=.5) {
          const start=interpolate(b,a,trim/ab),end=interpolate(b,c,trim/bc);
          const candidate=[start];
          for (let j=1;j<=12;j++) {
            const t=j/12,s=1-t;
            candidate.push({x:s*s*start.x+2*s*t*b.x+t*t*end.x,
              depth:s*s*start.depth+2*s*t*b.depth+t*t*end.depth});
          }
          const all=[result[result.length-1],...candidate,c];
          if (all.slice(1).every((p,j) => nav.segmentClear(all[j],p,obstacles,radius))) { curve=candidate;break; }
        }
        if (curve) result.push(...curve);
        else result.push({...b});
      }
      result.push({...points[points.length-1]});
      return result.filter((p,i) => !i || distance(p,result[i-1])>EPS);
    }
    function routeTo(goal) {
      // Extra clearance creates space for rounded corners; narrow spaces use the
      // exact footprint planner and safely brake at corners that cannot be rounded.
      let planned=nav.planRoute({start:position,goal,obstacles,radius:radius+.012});
      if (planned.status !== 'ready') planned=nav.planRoute({start:position,goal,obstacles,radius});
      if (planned.status === 'ready') planned={...planned,path:rounded(planned.path)};
      return planned;
    }
    function block(message, blockedId = id) {
      if (blockedId !== null) events.push({id:blockedId,outcome:'blocked'});
      path=[];next=0;target=null;id=null;speed=0;velocity={x:0,depth:0};
      movementContext=null;
      status='blocked';reason=message;
    }
    function finish() {
      const arrivedId=id;
      path=[];next=0;target=null;id=null;speed=0;velocity={x:0,depth:0};
      movementContext=null;
      status='idle';reason='Arrived and settled';
      if (arrivedId !== null) events.push({id:arrivedId,outcome:'arrived'});
    }
    function installRoute(planned, preserveSpeed) {
      const priorYaw = yaw;
      path=planned.path.map(p => ({...p}));next=path.length>1 ? 1 : path.length;
      if (!preserveSpeed) speed=0;
      else if (next < path.length && Math.abs(wrap(angle(position,path[next])-priorYaw))>.12) {
        // A moved UI panel can invalidate the old braking space. Hold at the
        // exact current point instead of carrying momentum through new geometry.
        speed=0;velocity={x:0,depth:0};
      }
      status='traveling';reason=planned.reason;
    }
    function moveTo(command) {
      if (!command || !Number.isSafeInteger(command.id) || command.id < 0) throw new TypeError('Move requires an integer intention ID');
      const dest=command.destination || {};
      const goal=validPoint(dest);
      let nextGait=dest.gait === undefined || dest.gait === 'auto' ? 'walk' : dest.gait;
      const policy=getGaitPolicy();
      const context=dest.movementContext === undefined ? null : policy?.normalize(dest.movementContext);
      if (dest.movementContext !== undefined && !context) return false;
      if (!Object.hasOwn(SPEEDS,nextGait)) throw new TypeError('Unknown travel gait');
      const nextPace=dest.pace === undefined ? 1 : dest.pace;
      if (!Number.isFinite(nextPace)) throw new TypeError('Pace must be finite');
      const planned=routeTo(goal);
      events=[];
      id=command.id;target=goal;movementContext=context;
      if (planned.status !== 'ready') { block(planned.reason);return false; }
      if (context) {
        nextGait=policy.select(planned.path,context);
        if (!nextGait) { block('No certified gait for this room route');return false; }
      }
      gait=nextGait;pace=clamp(nextPace,.65,1.35);
      installRoute(planned,status === 'traveling' || status === 'stopping');
      return true;
    }
    function stop({immediate=false} = {}) {
      events=[];id=null;target=null;movementContext=null;
      if (immediate || speed<EPS || next>=path.length) {
        path=[];next=0;speed=0;velocity={x:0,depth:0};status='idle';reason='Holding position';
      } else { status='stopping';reason='Finishing a controlled stop'; }
      return snapshot();
    }
    function setObstacles(input) {
      const updated=layout(input),key=JSON.stringify(updated);
      if (key === obstacleKey) return nav.isPointClear(position,obstacles,radius);
      obstacles=updated;obstacleKey=key;
      if (!nav.isPointClear(position,obstacles,radius)) { block('A panel overlaps the current position');return false; }
      if (target && id !== null) {
        const planned=routeTo(target);
        if (planned.status !== 'ready') { block(planned.reason);return false; }
        let preserveSpeed=true;
        if (movementContext) {
          const policy=getGaitPolicy();
          movementContext=policy?.afterLayout(movementContext);
          const nextGait=movementContext && policy.select(planned.path,movementContext);
          if (!nextGait) { block('Layout changed; no certified grounded gait');return false; }
          if (nextGait!==gait) { gait=nextGait;speed=0;velocity={x:0,depth:0};preserveSpeed=false; }
        }
        installRoute(planned,preserveSpeed);
      } else if (status === 'stopping') {
        const remaining=[position,...path.slice(next)];
        if (!remaining.slice(1).every((p,i) => nav.segmentClear(remaining[i],p,obstacles,radius))) stop({immediate:true});
      } else if (status === 'blocked') { status='idle';reason='Room position is clear'; }
      return true;
    }
    function corner(index) {
      if (index<=0 || index>=path.length-1) return 0;
      return Math.abs(wrap(angle(path[index],path[index+1])-angle(path[index-1],path[index])));
    }
    function speedEnvelope() {
      let remaining=0,limit=SPEEDS[gait]*pace;
      function endStepLimit(distanceLeft, terminalSpeed) {
        // Include this step's trapezoidal travel in the stopping-distance bound.
        // Using sqrt(2*a*d) at the old position brakes one frame too late.
        const adt=ACCELERATION*STEP;
        const discriminant=adt*adt-4*adt*speed+8*ACCELERATION*distanceLeft+4*terminalSpeed*terminalSpeed;
        return Math.max(0,(-adt+Math.sqrt(Math.max(0,discriminant)))*.5);
      }
      let prior=position;
      for (let j=next;j<path.length;j++) {
        const len=distance(prior,path[j]);remaining+=len;
        const bend=corner(j);
        // A polygon corner left after clearance checks must be taken from rest.
        if (bend>.35 || j===path.length-1) {
          limit=Math.min(limit,endStepLimit(remaining,0));
          break;
        }
        if (bend>1e-5 && remaining<.13) {
          const radiusAtCorner=Math.min(distance(path[j-1],path[j]),distance(path[j],path[j+1]))/bend;
          const cornerSpeed=TURN_RATE*.75*radiusAtCorner;
          limit=Math.min(limit,endStepLimit(remaining,cornerSpeed));
        }
        prior=path[j];
      }
      return limit;
    }
    function integrate(faceViewer) {
      clock+=STEP;
      if (status !== 'traveling' && status !== 'stopping') {
        if (faceViewer) yaw=wrap(yaw+clamp(wrap(-yaw),-TURN_RATE*STEP,TURN_RATE*STEP));
        return;
      }
      if (next>=path.length) {
        if (status === 'traveling') finish(); else stop({immediate:true});
        return;
      }
      const aim=angle(position,path[next]);
      yaw=wrap(yaw+clamp(wrap(aim-yaw),-TURN_RATE*STEP,TURN_RATE*STEP));
      const alignment=Math.pow(Math.max(0,Math.cos(wrap(aim-yaw))),4);
      const requested=status==='stopping' ? 0 : speedEnvelope()*alignment;
      const oldSpeed=speed;
      speed=Math.max(0,speed+clamp(requested-speed,-ACCELERATION*STEP,ACCELERATION*STEP));
      let travel=(oldSpeed+speed)*.5*STEP;
      const before={...position};
      let budget=path.length+1;
      while (travel>EPS && next<path.length && budget-->0) {
        const p=path[next],len=distance(position,p);
        const step=Math.min(travel,len);
        const candidate=len<EPS ? {...p} : interpolate(position,p,step/len);
        if (!nav.segmentClear(position,candidate,obstacles,radius)) { block('Route invalidated by room geometry');return; }
        position=candidate;travel-=step;
        if (len-step<1e-8) {
          position={...p};
          const hard=corner(next)>.35;
          next++;
          if (hard) { speed=0;travel=0;break; }
        } else break;
      }
      velocity={x:(position.x-before.x)/STEP,depth:(position.depth-before.depth)/STEP};
      if (next>=path.length) {
        if (status==='traveling') finish(); else stop({immediate:true});
      } else if (status==='stopping' && speed<EPS) stop({immediate:true});
    }
    function snapshot() {
      return copy({position,velocity,speed,yaw,status,reason,clock,
        route:next<path.length ? [position,...path.slice(next)] : [],target,id,gait,pace,events:[]});
    }
    function update(dt,context = {}) {
      if (!context.paused && !context.hidden && !context.reducedMotion) {
        accumulator+=Number.isFinite(dt) ? clamp(dt,0,.1) : 0;
        while (accumulator+1e-12>=STEP) {
          accumulator=Math.max(0,accumulator-STEP);
          integrate(context.faceViewer === true);
        }
      }
      if (context.reducedMotion && !context.paused && !context.hidden && context.faceViewer) yaw=0;
      const result={...snapshot(),events:copy(events)};events=[];
      return result;
    }
    return Object.freeze({moveTo,update,stop,setObstacles,snapshot,previewRoute(goal){return copy(routeTo(validPoint(goal)));}});
  }
  return Object.freeze({createMotion,SPEEDS});
});
