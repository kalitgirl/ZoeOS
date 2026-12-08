/* Renderer-neutral wardrobe transactions, not a clothing artwork generator.
 * Catalog bindings and resource records must come from the actual imported
 * model and decoded artwork/motions. Core part IDs alone cannot establish that
 * artwork is independent or that hidden skin has been painted; those metadata
 * declarations require authoring review. This module never loads or draws art.
 */
(function(root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ZoeLive2DWardrobe = factory();
})(typeof globalThis !== 'undefined' ? globalThis : this, function() {
  'use strict';
  const SLOTS = Object.freeze(['upper_outer', 'upper_mid', 'upper_inner', 'lower_outer',
    'lower_inner', 'headwear', 'eyewear', 'footwear_outer', 'footwear_inner', 'handwear', 'neckwear']);
  const SLOT_GROUPS = Object.freeze([['upper_inner', 'upper_mid', 'upper_outer'],
    ['lower_inner', 'lower_outer'], ['footwear_inner', 'footwear_outer']]);
  const ACTIONS = Object.freeze({wearable: ['put_on', 'take_off'], equipment: ['show', 'stow']});
  const copy = value => JSON.parse(JSON.stringify(value));
  const fail = reason => { throw new TypeError(`invalid_live2d_wardrobe:${reason}`); };
  const record = value => value && typeof value === 'object' && !Array.isArray(value);
  const id = value => typeof value === 'string' && /^[A-Za-z][A-Za-z0-9_-]*$/.test(value);
  function ids(values, label) {
    if (!Array.isArray(values) || values.some(value => !id(value)) || new Set(values).size !== values.length) fail(label);
    return new Set(values);
  }
  function mapped(values, label) {
    if (!Array.isArray(values)) fail(label);
    const result = new Map();
    for (const value of values) {
      if (!record(value) || !id(value.id) || result.has(value.id)) fail(label);
      result.set(value.id, value);
    }
    return result;
  }
  function validateCatalog(catalog, resources) {
    if (!record(catalog) || catalog.schema_version !== 1 || !id(catalog.model_id) || !id(catalog.identity_id)
      || !record(catalog.bindings) || !record(resources)) fail('schema');
    if (resources.model_id !== catalog.model_id || resources.identity_id !== catalog.identity_id) fail('model_identity');
    const actual = ids(resources.actualPartIds, 'actual_parts');
    const loaded = ids(resources.loadedArtworkPartIds, 'loaded_artwork');
    const parameters = ids(resources.actualParameterIds, 'actual_parameters');
    if ([...loaded].some(part => !actual.has(part))) fail('loaded_unknown_part');
    const protectedParameters = ids(catalog.base_opacity_parameter_ids, 'base_opacity_parameters');
    if ([...protectedParameters].some(parameter => !parameters.has(parameter))) fail('protected_unknown_parameter');
    const parts = mapped(catalog.bindings.parts, 'parts');
    if (parts.size !== actual.size || [...actual].some(part => !parts.has(part))) fail('unclassified_model_part');
    const attachments = mapped(catalog.attachments, 'attachments');
    const items = mapped(catalog.items, 'items');
    const motions = mapped(resources.motions, 'motions');
    const base = new Set();
    for (const part of parts.values()) {
      if (!actual.has(part.id)) fail('part_absent_from_model');
      if (part.model_id !== catalog.model_id || part.identity_id !== catalog.identity_id) fail('part_identity');
      if (!['base', 'overlay', 'equipment'].includes(part.kind) || !Number.isFinite(part.draw_order)) fail('part_metadata');
      if (part.kind === 'base') base.add(part.id);
      else if (part.independent !== true || part.contains_base_skin !== false) fail('fused_or_unreviewed_art');
    }
    if (!base.size) fail('missing_base');
    if ([...base].some(part => !loaded.has(part))) fail('base_art_not_loaded');
    for (const attachment of attachments.values()) {
      if (!base.has(attachment.part_id)) fail('attachment_requires_base_part');
    }
    for (const part of parts.values()) {
      if (part.attachment_id !== undefined && part.attachment_id !== null && !attachments.has(part.attachment_id)) fail('unknown_attachment');
      if (part.kind === 'equipment' && !attachments.has(part.attachment_id)) fail('equipment_requires_attachment');
      if (part.kind === 'overlay') {
        const covers = ids(part.covers_base_part_ids, 'covered_base_parts');
        if (!covers.size || [...covers].some(target => !base.has(target)
          || part.draw_order <= parts.get(target).draw_order)) fail('overlay_draw_order');
      }
    }
    const owners = new Map();
    for (const item of items.values()) {
      if (!Object.hasOwn(ACTIONS, item.kind) || item.model_id !== catalog.model_id
        || item.identity_id !== catalog.identity_id || !record(item.motions)) fail('item_metadata');
      if (item.kind === 'wearable' ? !SLOTS.includes(item.slot) : item.slot !== 'equipment') fail('item_slot');
      const itemParts = ids(item.part_ids, 'item_parts');
      if (!itemParts.size || [...itemParts].some(part => !parts.has(part)
        || parts.get(part).kind !== (item.kind === 'wearable' ? 'overlay' : 'equipment'))) fail('item_part_kind');
      if (Object.keys(item.motions).some(action => !ACTIONS[item.kind].includes(action))) fail('item_motion_action');
      for (const motion of Object.values(item.motions)) if (!id(motion)) fail('item_motion_id');
      for (const part of itemParts) {
        const previous = owners.get(part);
        if (previous && (item.kind === 'equipment' || previous.slot !== item.slot)) fail('shared_concurrent_part');
        owners.set(part, item);
      }
    }
    // Garments covering the same base surface must retain their inner-to-outer
    // stacking, even when two items have different numbers of meshes.
    for (const group of SLOT_GROUPS) for (const inner of items.values()) for (const outer of items.values()) {
      const low = group.indexOf(inner.slot), high = group.indexOf(outer.slot);
      if (inner.kind !== 'wearable' || outer.kind !== 'wearable' || low < 0 || high <= low) continue;
      for (const aId of inner.part_ids) for (const bId of outer.part_ids) {
        const a = parts.get(aId), b = parts.get(bId);
        if (a.covers_base_part_ids.some(target => b.covers_base_part_ids.includes(target))
          && a.draw_order >= b.draw_order) fail('garment_stack_order');
      }
    }
    // Optional cloth parameters must be reviewed garment-exclusive resource bindings.
    const physics = mapped(resources.garmentPhysicsParameters ?? [], 'garment_physics_parameters');
    for (const binding of physics.values()) {
      const part = parts.get(binding.part_id);
      if (!parameters.has(binding.id) || protectedParameters.has(binding.id)
        || part?.kind !== 'overlay' || !attachments.has(part.attachment_id)
        || binding.model_id !== catalog.model_id || binding.identity_id !== catalog.identity_id
        || binding.garment_only_reviewed !== true || binding.attachment_preserved_reviewed !== true
        || ![binding.min, binding.neutral, binding.max].every(Number.isFinite)
        || binding.min >= binding.max || binding.neutral < binding.min || binding.neutral > binding.max
        || !Number.isFinite(binding.max-binding.min))
        fail('unreviewed_garment_physics_binding');
    }
    const physicsOwners = new Set();
    for (const item of items.values()) {
      if (item.secondary_motion === undefined) continue;
      if (item.kind !== 'wearable' || !Array.isArray(item.secondary_motion)) fail('item_physics_metadata');
      for (const b of item.secondary_motion) {
        const resource = physics.get(b?.parameter_id);
        if (!resource || !item.part_ids.includes(resource.part_id) || physicsOwners.has(resource.id)
          || !['x','y'].includes(b.axis) || !Number.isFinite(b.gain) || Math.abs(b.gain) > 1 || b.gain === 0)
          fail('invalid_item_physics_binding');
        physicsOwners.add(resource.id);
      }
    }
    for (const motion of motions.values()) {
      if (motion.model_id !== catalog.model_id || motion.identity_id !== catalog.identity_id) fail('motion_identity');
      if (!Number.isFinite(motion.duration) || motion.duration <= 0) fail('motion_duration');
      for (const field of ['part_opacity_ids', 'part_visibility_ids', 'parameter_ids']) ids(motion[field], `motion_${field}`);
      if (motion.parameter_ids.some(parameter => physicsOwners.has(parameter))) fail('garment_physics_motion_conflict');
      if (motion.part_opacity_ids.concat(motion.part_visibility_ids).some(part => !actual.has(part))
        || motion.parameter_ids.some(parameter => !parameters.has(parameter))) fail('motion_unknown_target');
    }
    return catalog;
  }
  function createController(catalog, resources) {
    validateCatalog(catalog, resources);
    // Copy once at the boundary so callers cannot rewrite an in-flight catalog.
    catalog = copy(catalog); resources = copy(resources);
    const parts = new Map(catalog.bindings.parts.map(part => [part.id, part]));
    const items = new Map(catalog.items.map(item => [item.id, item]));
    const motions = new Map(resources.motions.map(motion => [motion.id, motion]));
    const loaded = new Set(resources.loadedArtworkPartIds);
    const physics = new Map((resources.garmentPhysicsParameters ?? []).map(b => [b.id, b]));
    const protectedParameters = new Set(catalog.base_opacity_parameter_ids);
    const base = [...parts.values()].filter(part => part.kind === 'base');
    const slots = Object.fromEntries(SLOTS.map(slot => [slot, null]));
    const shown = new Set();
    let transition = null, revision = 0, nextToken = 1;
    const blocked = (error, blockers = [error]) => ({ok: false, error, blockers: [...blockers]});
    function availability(item, action) {
      const blockers = [];
      for (const part of item.part_ids) if (!loaded.has(part)) blockers.push(`artwork_not_loaded:${part}`);
      const motionId = item.motions[action], motion = motions.get(motionId);
      if (!motion) blockers.push(`authored_motion_not_loaded:${action}`);
      else {
        if (motion.base_parts_unchanged !== true) blockers.push(`base_preservation_unreviewed:${motion.id}`);
        if (motion.part_opacity_ids.concat(motion.part_visibility_ids).some(part => parts.get(part)?.kind === 'base')
          || motion.parameter_ids.some(parameter => protectedParameters.has(parameter))) blockers.push(`motion_changes_base:${motion.id}`);
        if (motion.part_opacity_ids.concat(motion.part_visibility_ids).some(part => !item.part_ids.includes(part))) blockers.push(`motion_changes_other_item:${motion.id}`);
      }
      return blockers;
    }
    function prepare(command) {
      if (!record(command) || Object.keys(command).some(key => !['action', 'item_id'].includes(key))) return blocked('invalid_command');
      const item = items.get(command.item_id);
      if (!item) return blocked('unknown_item');
      if (!ACTIONS[item.kind].includes(command.action)) return blocked('invalid_action_for_item');
      const blockers = availability(item, command.action);
      if (blockers.length) return blocked('unavailable', blockers);
      if (command.action === 'put_on' && slots[item.slot] !== null) return blocked('slot_occupied');
      if (command.action === 'take_off' && slots[item.slot] !== item.id) return blocked('item_not_worn');
      if (command.action === 'show' && shown.has(item.id)) return blocked('equipment_already_shown');
      if (command.action === 'stow' && !shown.has(item.id)) return blocked('equipment_not_shown');
      if (command.action === 'show') {
        const anchors = new Set(item.part_ids.map(part => parts.get(part).attachment_id));
        for (const current of shown) if (items.get(current).part_ids.some(part => anchors.has(parts.get(part).attachment_id))) return blocked('attachment_occupied');
      }
      return {ok: true, item, motion: motions.get(item.motions[command.action])};
    }
    function start(command, prepared) {
      transition = {token: nextToken++, action: command.action, item_id: prepared.item.id,
        motion_id: prepared.motion.id, duration: prepared.motion.duration, elapsed: 0, status: 'playing'};
      return {ok: true, transition: copy(transition)};
    }
    function snapshot() {
      return {model_id: catalog.model_id, identity_id: catalog.identity_id, revision,
        slots: {...slots}, equipment: [...shown].sort(), transition: transition ? copy(transition) : null};
    }
    function composition() {
      const selected = Object.values(slots).filter(Boolean).concat([...shown]);
      const result = base.map(part => ({id: part.id, kind: 'base', draw_order: part.draw_order, visible: true, opacity: 1}));
      for (const itemId of selected) {
        const item = items.get(itemId);
        for (const partId of item.part_ids) {
          const part = parts.get(partId);
          result.push({id: part.id, kind: part.kind, item_id: itemId, slot: item.slot,
            draw_order: part.draw_order, attachment_id: part.attachment_id ?? null, visible: true, opacity: 1});
        }
      }
      result.sort((a, b) => a.draw_order - b.draw_order || a.id.localeCompare(b.id));
      return {model_id: catalog.model_id, identity_id: catalog.identity_id, parts: result};
    }
    function secondaryMotionPlan(loads) {
      if (!record(loads) || Object.keys(loads).some(key => !['x','y'].includes(key))
        || ![loads.x, loads.y].every(v => Number.isFinite(v) && Math.abs(v) <= 1))
        return blocked('invalid_physics_load');
      // Dressing animation owns the scene during a transaction.
      if (transition) return {ok:true, revision, suspended:true, parameters:[]};
      const selected = new Set(Object.values(slots).filter(Boolean));
      const result = [];
      for (const item of items.values()) for (const b of item.secondary_motion ?? []) {
        const resource = physics.get(b.parameter_id);
        if (!loaded.has(resource.part_id)) continue;
        const active = selected.has(item.id);
        const u = active ? loads[b.axis] * b.gain : 0;
        const value = u >= 0 ? resource.neutral + u*(resource.max-resource.neutral)
          : resource.neutral + u*(resource.neutral-resource.min);
        result.push({id:resource.id, part_id:resource.part_id, item_id:item.id,
          value:Math.max(resource.min,Math.min(resource.max,value)), active});
      }
      // Neutral values for unselected loaded bindings clear residual motion after removal.
      return {ok:true, revision, suspended:false, parameters:result};
    }
    return {
      snapshot, composition, secondaryMotionPlan,
      capabilities() {
        return [...items.values()].map(item => ({id: item.id, kind: item.kind, slot: item.slot,
          actions: Object.fromEntries(ACTIONS[item.kind].map(action => {
            const blockers = availability(item, action); return [action, {available: blockers.length === 0, blockers}];
          }))}));
      },
      begin(command) {
        if (transition) return blocked('transition_active');
        const prepared = prepare(command); return prepared.ok ? start(command, prepared) : prepared;
      },
      advance(seconds) {
        if (!Number.isFinite(seconds) || seconds < 0) return blocked('invalid_delta');
        if (!transition) return blocked('no_transition');
        transition.elapsed = Math.min(transition.duration, transition.elapsed + seconds);
        if (transition.elapsed === transition.duration) transition.status = 'awaiting_completion';
        return {ok: true, transition: copy(transition)};
      },
      complete(token, motionId) {
        if (!transition || transition.token !== token || transition.motion_id !== motionId) return blocked('stale_motion_completion');
        if (transition.status !== 'awaiting_completion') return blocked('motion_not_finished');
        const item = items.get(transition.item_id);
        if (transition.action === 'put_on') slots[item.slot] = item.id;
        else if (transition.action === 'take_off') slots[item.slot] = null;
        else if (transition.action === 'show') shown.add(item.id);
        else shown.delete(item.id);
        transition = null; revision++;
        return {ok: true, state: snapshot()};
      },
      cancel(token) {
        if (!transition || transition.token !== token) return blocked('stale_transition');
        transition = null;
        return {ok: true, state: snapshot()};
      },
      interrupt(command) {
        const prepared = prepare(command);
        if (!prepared.ok) return prepared; // Invalid replacements retain the current transaction.
        const interrupted = transition?.token ?? null;
        return {...start(command, prepared), interrupted};
      },
    };
  }
  // Body-local development solver. Authored mesh coordinates and body colliders
  // must be supplied by the renderer; this does not generate or load wardrobe art.
  // Explicit capsule colliders use full triangle coverage checks. Legacy circle
  // colliders retain vertex-only semantics for compatibility with older assets.
  function garmentCollider(c){
    if(!record(c)||!Number.isFinite(c.radius)||c.radius<=0||c.radius>10000)return null;
    const capsule=c.kind==='capsule';
    if(!capsule&&c.kind!==undefined&&c.kind!=='circle')return null;
    const a=capsule?{x:c.ax,y:c.ay}:{x:c.x,y:c.y};
    const b=capsule?{x:c.bx,y:c.by}:{...a};
    if(![a.x,a.y,b.x,b.y].every(x=>Number.isFinite(x)&&Math.abs(x)<=10000))return null;
    if(c.resolveEdges!==undefined&&typeof c.resolveEdges!=='boolean')return null;
    if(c.surface!==undefined&&typeof c.surface!=='boolean')return null;
    const surface=capsule||c.surface===true;
    if(c.resolveEdges===true&&!surface)return null;
    if(c.id!==undefined&&(typeof c.id!=='string'||!c.id.trim()||c.id.length>128))return null;
    return {a,b,radius:c.radius,surface,kind:capsule?'capsule':'circle',id:c.id,resolveEdges:c.resolveEdges===true};
  }
  function garmentNearest(p,a,b){
    const dx=b.x-a.x,dy=b.y-a.y,d=dx*dx+dy*dy;
    const t=d>0?Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/d)):0;
    return {x:a.x+t*dx,y:a.y+t*dy};
  }
  function garmentDistance(p,a,b){const q=garmentNearest(p,a,b);return Math.hypot(p.x-q.x,p.y-q.y);}
  function garmentCross(a,b,c){return (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);}
  function garmentSegmentDistance(a,b,c,d){
    const x=garmentCross(a,b,c),y=garmentCross(a,b,d),z=garmentCross(c,d,a),w=garmentCross(c,d,b);
    if(((x>0&&y<0)||(x<0&&y>0))&&((z>0&&w<0)||(z<0&&w>0)))return 0;
    return Math.min(garmentDistance(a,c,d),garmentDistance(b,c,d),garmentDistance(c,a,b),garmentDistance(d,a,b));
  }
  // Closest separated feature pair with its cloth-edge barycentric coordinate.
  // Reject centerline crossings instead of guessing a penetration normal.
  function garmentEdgeContact(a,b,c,d){
    if(garmentSegmentDistance(a,b,c,d)<1e-10)return null;
    const dx=b.x-a.x,dy=b.y-a.y,len=dx*dx+dy*dy;
    if(len<1e-12)return null;
    const at=p=>Math.max(0,Math.min(1,((p.x-a.x)*dx+(p.y-a.y)*dy)/len));
    const pair=(t,q)=>{const x=a.x+t*dx-q.x,y=a.y+t*dy-q.y;return {t,x,y,distance:Math.hypot(x,y)};};
    return [pair(0,garmentNearest(a,c,d)),pair(1,garmentNearest(b,c,d)),pair(at(c),c),pair(at(d),d)].reduce((best,p)=>p.distance<best.distance?p:best);
  }
  function garmentInsideTriangle(p,a,b,c){
    const x=garmentCross(a,b,p),y=garmentCross(b,c,p),z=garmentCross(c,a,p);
    return (x>=0&&y>=0&&z>=0)||(x<=0&&y<=0&&z<=0);
  }
  // Optional reviewed seam pairs join duplicated boundary vertices without
  // changing texture coordinates or welding independent artwork.
  function garmentSeams(mesh, vertices, edgeCounts){
    const pairs=mesh.seams===undefined?[]:mesh.seams;
    if(!Array.isArray(pairs)||pairs.length>256)fail('mesh_seams');
    const boundary=new Set();
    for(const [key,count] of edgeCounts)if(count===1)for(const i of key.split(':'))boundary.add(Number(i));
    const used=new Set();
    return pairs.map(p=>{
      if(!Array.isArray(p)||p.length!==2||p.some(i=>!Number.isInteger(i)||i<0||i>=vertices.length||!boundary.has(i)||used.has(i))||p[0]===p[1])fail('mesh_seam_pair');
      const [i,j]=p,a=vertices[i],b=vertices[j];
      if(Math.hypot(a.x-b.x,a.y-b.y)>1e-8)fail('mesh_seam_rest_gap');
      used.add(i);used.add(j);return [i,j];
    });
  }
  function createMeshSolver(mesh, material) {
    const clamp = (x,a,b) => Math.max(a,Math.min(b,x));
    const finite = Number.isFinite;
    if (!record(mesh) || !Array.isArray(mesh.vertices) || !Array.isArray(mesh.triangles)
      || mesh.vertices.length < 3 || mesh.vertices.length > 512
      || !mesh.triangles.length || mesh.triangles.length > 1024 || !record(material))
      fail('mesh_schema');
    const {elasticity,damping,maxStretch,maxDisplacement} = material;
    if (![elasticity,damping,maxStretch,maxDisplacement].every(finite)
      || elasticity < 1 || elasticity > 200 || damping < 1 || damping > 40
      || maxStretch < 0.01 || maxStretch > .25 || maxDisplacement <= 0 || maxDisplacement > 100)
      fail('mesh_material');
    let rest = mesh.vertices.map(v => {
      if (!record(v) || ![v.x,v.y].every(finite) || Math.abs(v.x)>10000 || Math.abs(v.y)>10000
        || typeof v.pinned !== 'boolean') fail('mesh_vertex');
      return {x:v.x,y:v.y,pinned:v.pinned};
    });
    if (!rest.some(v=>v.pinned) || !rest.some(v=>!v.pinned)) fail('mesh_attachment');
    const area = (a,b,c) => (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
    const edges = new Map(), adjacency = rest.map(()=>new Set()), seenTriangles=new Set(), edgeCounts=new Map();
    const triangles = mesh.triangles.map(tri => {
      if (!Array.isArray(tri) || tri.length!==3 || new Set(tri).size!==3
        || tri.some(i=>!Number.isInteger(i)||i<0||i>=rest.length)) fail('mesh_triangle');
      const key=[...tri].sort((a,b)=>a-b).join(':');
      if(seenTriangles.has(key)) fail('mesh_duplicate_triangle');seenTriangles.add(key);
      const a=area(...tri.map(i=>rest[i]));if(Math.abs(a)<1e-5)fail('mesh_degenerate_triangle');
      for(let k=0;k<3;k++){
        const i=tri[k],j=tri[(k+1)%3],key=[i,j].sort((a,b)=>a-b).join(':');
        adjacency[i].add(j);adjacency[j].add(i);edgeCounts.set(key,(edgeCounts.get(key)||0)+1);
        if(!edges.has(key)){const length=Math.hypot(rest[i].x-rest[j].x,rest[i].y-rest[j].y);if(length<1e-5)fail('mesh_edge');edges.set(key,{i,j,length});}
      }
      return {indices:[...tri],area:a};
    });
    const connected=new Set(rest.map((v,i)=>v.pinned?i:-1).filter(i=>i>=0)),queue=[...connected];
    while(queue.length){for(const j of adjacency[queue.shift()])if(!connected.has(j)){connected.add(j);queue.push(j);}}
    if(connected.size!==rest.length||adjacency.some(a=>!a.size))fail('mesh_unattached_component');
    const seams=garmentSeams(mesh,rest,edgeCounts);
    const resetVertices=()=>rest.map(v=>({x:v.x,y:v.y,vx:0,vy:0}));
    let state=resetVertices();
    function reset(){state=resetVertices();}
    // Private transaction snapshot, including moving rest geometry and velocity.
    function checkpoint(){return {rest:rest.map(v=>({...v})),state:state.map(v=>({...v}))};}
    function restore(saved){rest=saved.rest.map(v=>({...v}));state=saved.state.map(v=>({...v}));}
    // Private retarget operation: preserve relative displacement and velocity,
    // but keep original authored edge lengths and triangle orientation.
    function retarget(target,rotation){
      const next=state.map((v,i)=>{
        const a=rest[i],b=target[i],m=rotation[i];
        if(a.pinned)return {x:b.x,y:b.y,vx:0,vy:0};
        const x=v.x-a.x,y=v.y-a.y;
        return {x:b.x+m.c*x-m.s*y,y:b.y+m.s*x+m.c*y,
          vx:m.c*v.vx-m.s*v.vy,vy:m.s*v.vx+m.c*v.vy};
      });
      rest=target.map(v=>({...v}));state=next;
    }
    function step(input){
      if(!record(input)||![input.dt,input.x,input.y].every(finite)||input.dt<0||input.dt>.1
        ||Math.abs(input.x)>1||Math.abs(input.y)>1
        ||(input.colliders!==undefined&&!Array.isArray(input.colliders)))return {ok:false,error:'invalid_mesh_input'};
      const localLoads=input.vertexLoads;
      if(localLoads!==undefined&&(!Array.isArray(localLoads)||localLoads.length!==rest.length||Array.from(localLoads).some(v=>!record(v)||![v.x,v.y].every(finite)||Math.hypot(v.x,v.y)>.50000001)))return {ok:false,error:'invalid_mesh_vertex_loads'};
      const raw=input.colliders??[];
      if(raw.length>64)return {ok:false,error:'invalid_mesh_collider'};
      const colliders=raw.map(garmentCollider);
      if(colliders.some(c=>!c))return {ok:false,error:'invalid_mesh_collider'};
      const surfaces=colliders.filter(c=>c.surface);
      const next=state.map(v=>({...v})), steps=Math.max(1,Math.ceil(input.dt*120)),h=input.dt/steps,eps=1e-5;
      const pin=()=>{rest.forEach((r,i)=>{if(r.pinned){next[i].x=r.x;next[i].y=r.y;}});};
      function project(){
        for(const {i,j,length} of edges.values()){
          const a=next[i],b=next[j],dx=b.x-a.x,dy=b.y-a.y,d=Math.hypot(dx,dy);
          if(d<1e-10)continue;
          const target=clamp(d,length*(1-maxStretch),length*(1+maxStretch)),w1=rest[i].pinned?0:1,w2=rest[j].pinned?0:1;
          if(w1+w2===0)continue;
          const f=(d-target)/(d*(w1+w2));a.x+=dx*f*w1;a.y+=dy*f*w1;b.x-=dx*f*w2;b.y-=dy*f*w2;
        }
        // Recover shallow surface contact only on free endpoints.
        for(const {i,j} of edges.values())for(const c of surfaces){
          if(!c.resolveEdges)continue;
          const a=next[i],b=next[j],hit=garmentEdgeContact(a,b,c.a,c.b);
          if(!hit||hit.distance>=c.radius)continue;
          const u=1-hit.t,v=hit.t,w1=rest[i].pinned?0:u,w2=rest[j].pinned?0:v;
          const mass=w1*u+w2*v;if(mass<1e-10)continue;
          const push=Math.min(c.radius-hit.distance,maxDisplacement)/mass;
          const nx=hit.x/hit.distance,ny=hit.y/hit.distance;
          a.x+=nx*push*w1;a.y+=ny*push*w1;b.x+=nx*push*w2;b.y+=ny*push*w2;
        }
        for(let i=0;i<next.length;i++){
          if(rest[i].pinned)continue;const v=next[i],r=rest[i];
          for(const c of colliders){
            const q=garmentNearest(v,c.a,c.b),dx=v.x-q.x,dy=v.y-q.y,d=Math.hypot(dx,dy);
            if(d<c.radius){
              const sx=c.b.x-c.a.x,sy=c.b.y-c.a.y,n=Math.hypot(sx,sy);
              const nx=n>1e-10?-sy/n:1,ny=n>1e-10?sx/n:0;
              const sign=(r.x-q.x)*nx+(r.y-q.y)*ny<0?-1:1;
              v.x=q.x+(d>1e-10?dx/d:nx*sign)*c.radius;
              v.y=q.y+(d>1e-10?dy/d:ny*sign)*c.radius;
            }
          }
          const dx=v.x-r.x,dy=v.y-r.y,d=Math.hypot(dx,dy);
          if(d>maxDisplacement){v.x=r.x+dx*maxDisplacement/d;v.y=r.y+dy*maxDisplacement/d;}
        }
        // Apply the seam last, then independently verify every fabric and
        // collision constraint. Conflicting pins or contacts fail closed.
        for(const [i,j] of seams){
          const a=next[i],b=next[j],pa=rest[i].pinned,pb=rest[j].pinned;
          if(pa&&pb)continue;
          const x=pa?a.x:pb?b.x:(a.x+b.x)/2,y=pa?a.y:pb?b.y:(a.y+b.y)/2;
          if(!pa){a.x=x;a.y=y;}if(!pb){b.x=x;b.y=y;}
        }
        pin();
      }
      function verify(){
        let stretch=0;
        if(seams.some(([i,j])=>Math.hypot(next[i].x-next[j].x,next[i].y-next[j].y)>eps))return null;
        for(let i=0;i<next.length;i++){
          const v=next[i],r=rest[i];
          if(![v.x,v.y,v.vx,v.vy].every(finite)||Math.hypot(v.x-r.x,v.y-r.y)>maxDisplacement+eps
            ||(r.pinned&&(v.x!==r.x||v.y!==r.y)))return null;
          if(colliders.some(c=>garmentDistance(v,c.a,c.b)<c.radius-eps))return null;
        }
        for(const {i,j,length} of edges.values()){
          const d=Math.hypot(next[i].x-next[j].x,next[i].y-next[j].y),ratio=Math.abs(d/length-1);
          stretch=Math.max(stretch,ratio);if(ratio>maxStretch+eps)return null;
          if(surfaces.some(c=>garmentSegmentDistance(next[i],next[j],c.a,c.b)<c.radius-eps))return null;
        }
        for(const tri of triangles){
          const points=tri.indices.map(i=>next[i]);
          if(area(...points)/tri.area<.2)return null;
          // A capsule entirely inside a triangle can miss every vertex and edge.
          if(surfaces.some(c=>garmentInsideTriangle(c.a,...points)||garmentInsideTriangle(c.b,...points)))return null;
        }
        return stretch;
      }
      let stretch=0;
      for(let n=0;n<steps;n++){
        const before=next.map(v=>({x:v.x,y:v.y}));
        if(h>0)for(let i=0;i<next.length;i++){
          const v=next[i],r=rest[i];if(r.pinned)continue;
          const decay=Math.exp(-damping*h),force=80;
          v.vx=(v.vx+(elasticity*(r.x-v.x)+force*(input.x+(localLoads?.[i].x??0)))*h)*decay;
          v.vy=(v.vy+(elasticity*(r.y-v.y)+force*(input.y+(localLoads?.[i].y??0)))*h)*decay;
          v.x+=v.vx*h;v.y+=v.vy*h;
        }
        for(let j=0;j<32;j++)project();
        if(h>0)for(let i=0;i<next.length;i++){const v=next[i];v.vx=rest[i].pinned?0:(v.x-before[i].x)/h;v.vy=rest[i].pinned?0:(v.y-before[i].y)/h;}
        stretch=verify();
        if(stretch===null){reset();return {ok:false,error:'mesh_constraints_unsatisfied'};}
      }
      state=next;
      return {ok:true,vertices:next.map(({x,y})=>({x,y})),maxEdgeStrain:stretch};
    }
    return Object.freeze({step,reset,retarget,checkpoint,restore});
  }
  // Optional conservative swept validation of linearly interpolated accepted
  // world-space frames. Collider ordering and kind must stay stable while enabled.
  // Both circles and capsules are treated as solid surfaces in this mode.
  function garmentSweepGuard(solver,triangles,planPose=null){
    const topology=triangles.map(t=>[...t]);let previous=null;
    const mix=(a,b,t)=>({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t});
    const distance=(a,b,tri)=>garmentInsideTriangle(a,...tri)||garmentInsideTriangle(b,...tri)?0:
      Math.min(...tri.map((p,i)=>garmentSegmentDistance(p,tri[(i+1)%3],a,b)));
    function check(vertices,colliders){
      const eps=1e-5;let budget=100000;
      if(previous&&(previous.colliders.length!==colliders.length||colliders.some((c,i)=>c.kind!==previous.colliders[i].kind||c.id!==previous.colliders[i].id)))return false;
      for(let i=0;i<colliders.length;i++){
        const c=colliders[i],p=previous?.colliders[i]??c;
        // Remove the common collider translation before bounding relative speed.
        const rel=(v,a)=>({x:v.x-a.x,y:v.y-a.y});
        const b0=rel(p.b,p.a),b1=rel(c.b,c.a),zero={x:0,y:0};
        for(const tri of topology){
          const v0=tri.map(j=>rel(previous?.vertices[j]??vertices[j],p.a)),v1=tri.map(j=>rel(vertices[j],c.a));
          const speed=Math.max(...v0.map((v,j)=>Math.hypot(v.x-v1[j].x,v.y-v1[j].y)))+Math.hypot(b1.x-b0.x,b1.y-b0.y)+Math.abs(c.radius-p.radius);
          const clearance=u=>distance(zero,mix(b0,b1,u),v0.map((v,j)=>mix(v,v1[j],u)))-(p.radius+(c.radius-p.radius)*u);
          if(clearance(0)<-eps||clearance(1)<-eps)return false;
          function interval(lo,hi,depth){
            if(--budget<0)return false;
            const mid=(lo+hi)/2,d=clearance(mid);
            if(d < -eps)return false;
            if(d-speed*(hi-lo)/2>=-eps)return true;
            if(depth>=12)return false;
            return interval(lo,mid,depth+1)&&interval(mid,hi,depth+1);
          }
          if(!interval(0,1,0))return false;
        }
      }
      return true;
    }
    function single(input){
      if(input?.continuousCollision!==undefined&&typeof input.continuousCollision!=='boolean')return {ok:false,error:'invalid_mesh_sweep_policy'};
      if(!input?.continuousCollision){previous=null;return solver.step(input);}
      const saved=solver.checkpoint();
      let q,colliders;
      try{q=solver.step(input);if(!q.ok){solver.restore(saved);return q;}
        colliders=(input.colliders??[]).map(garmentCollider);
        const named=colliders.filter(c=>c.id!==undefined).map(c=>c.id);
        if(new Set(named).size!==named.length){solver.restore(saved);return {ok:false,error:'invalid_mesh_collider_identity'};}
        if(!check(q.vertices,colliders)){solver.restore(saved);return {ok:false,error:'mesh_sweep_unverified'};}
      }catch(e){solver.restore(saved);throw e;}
      previous={vertices:q.vertices.map(v=>({...v})),colliders,transforms:input.transforms?copy(input.transforms):null};return {...q,sweepVerified:true};
    }
    // Optional deterministic subdivision. Every accepted substep must pass
    // the same continuous guard; a failure rolls back the entire outer frame.
    function step(input){
      if(input?.adaptiveMovement!==undefined&&typeof input.adaptiveMovement!=='boolean')return {ok:false,error:'invalid_mesh_adaptive_policy'};
      if(!input?.adaptiveMovement)return single(input);
      if(input.continuousCollision!==true)return {ok:false,error:'invalid_mesh_adaptive_policy'};
      if(!record(input)||![input.dt,input.x,input.y].every(Number.isFinite)||input.dt<0||input.dt>.1||Math.abs(input.x)>1||Math.abs(input.y)>1)return {ok:false,error:'invalid_mesh_adaptive_input'};
      if(input.colliders!==undefined&&!Array.isArray(input.colliders))return {ok:false,error:'invalid_mesh_collider'};
      const raw=input.colliders??[],colliders=raw.map(garmentCollider);
      if(raw.length>64||colliders.some(c=>!c))return {ok:false,error:'invalid_mesh_collider'};
      const names=colliders.filter(c=>c.id!==undefined).map(c=>c.id);
      if(new Set(names).size!==names.length)return {ok:false,error:'invalid_mesh_collider_identity'};
      const synchronized=input.synchronizedSubsteps;
      if(synchronized!==undefined&&(!Number.isInteger(synchronized)||synchronized<1||synchronized>32))return {ok:false,error:'invalid_mesh_synchronized_substeps'};
      if(!previous){const q=single(input);return q.ok?{...q,substeps:1,...(synchronized!==undefined?{substepTrace:[q.vertices.map(v=>({...v}))]}:{})}:q;}
      const start=previous;
      if(colliders.length!==start.colliders.length||colliders.some((c,i)=>{const p=start.colliders[i];return c.kind!==p.kind||c.id!==p.id||c.surface!==p.surface||c.resolveEdges!==p.resolveEdges;}))return {ok:false,error:'mesh_sweep_unverified'};
      const travel=Math.max(0,...colliders.map((c,i)=>{const p=start.colliders[i];return Math.max(Math.hypot(c.a.x-p.a.x,c.a.y-p.a.y),Math.hypot(c.b.x-p.b.x,c.b.y-p.b.y),Math.abs(c.radius-p.radius));}));
      const plan=planPose?planPose(start.transforms,input.transforms):{steps:1,at:()=>({})};
      if(!plan)return {ok:false,error:'invalid_garment_pose'};
      const requiredCount=Math.max(1,Math.ceil(input.dt*120),Math.ceil(travel/4),plan.steps);
      if(synchronized!==undefined&&requiredCount>synchronized)return {ok:false,error:'mesh_synchronized_budget_exceeded'};
      const count=synchronized??requiredCount;
      if(count>32)return {ok:false,error:'mesh_adaptive_budget_exceeded'};
      const saved=solver.checkpoint();
      try{
        let q,peak=0,transported=false,rebased=false;const trace=[];
        for(let i=1;i<=count;i++){
          const u=i/count;
          const interpolated=colliders.map((c,j)=>{const p=start.colliders[j],a=mix(p.a,c.a,u),b=mix(p.b,c.b,u),radius=p.radius+(c.radius-p.radius)*u;
            return {...raw[j],radius,...(c.kind==='capsule'?{ax:a.x,ay:a.y,bx:b.x,by:b.y}:{x:a.x,y:a.y})};});
          q=single({...input,...plan.at(u),dt:input.dt/count,colliders:i===count?raw:interpolated});
          if(!q.ok){solver.restore(saved);previous=start;return q;}
          if(synchronized!==undefined)trace.push(q.vertices.map(v=>({...v})));
          peak=Math.max(peak,q.maxEdgeStrain);transported||=!!q.transported;rebased||=!!q.rebased;
        }
        return {...q,maxEdgeStrain:peak,...(planPose?{transported,rebased}:{}),substeps:count,...(synchronized!==undefined?{substepTrace:trace}:{})};
      }catch(e){solver.restore(saved);previous=start;throw e;}
    }
    function reset(){previous=null;solver.reset();}
    return Object.freeze({step,reset});
  }
  function createGarmentMesh(mesh,material){const solver=createMeshSolver(mesh,material);return garmentSweepGuard(solver,mesh.triangles);}
  // Renderer-neutral skeletal binding. Transforms are current, rigid bind-to-pose
  // matrices in one shared coordinate system; no inferred anatomy or artwork.
  function createBoundGarmentMesh(mesh, material, boneIds) {
    const bones=ids(boneIds,'garment_bones');
    if(!bones.size||bones.size>64||!record(mesh)||!Array.isArray(mesh.vertices))fail('bound_mesh_schema');
    const rootBone=[...bones][0];
    // Validate raw data before copying: JSON must not silently replace invalid coordinates.
    createGarmentMesh(mesh,material);
    const authored=copy(mesh);
    const bindings=authored.vertices.map(v=>{
      if(!Array.isArray(v.weights)||!v.weights.length||v.weights.length>4)fail('garment_weights');
      const used=new Set();let sum=0;
      for(const w of v.weights){
        if(!record(w)||!bones.has(w.bone)||used.has(w.bone)||!Number.isFinite(w.weight)||w.weight<=0||w.weight>1)fail('garment_weight');
        used.add(w.bone);sum+=w.weight;
      }
      if(Math.abs(sum-1)>1e-8)fail('garment_weight_sum');
      return v.weights.map(w=>({bone:w.bone,weight:w.weight/sum}));
    });
    material=copy(material);
    const finite=Number.isFinite,area=(a,b,c)=>(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
    const restAreas=authored.triangles.map(t=>area(...t.map(i=>authored.vertices[i])));
    const edgeKeys=new Set(),edges=[];
    for(const t of authored.triangles)for(let k=0;k<3;k++){
      const i=t[k],j=t[(k+1)%3],key=[i,j].sort((a,b)=>a-b).join(':');
      if(!edgeKeys.has(key)){edgeKeys.add(key);edges.push({i,j,length:Math.hypot(authored.vertices[i].x-authored.vertices[j].x,authored.vertices[i].y-authored.vertices[j].y)});}
    }
    let solver=null,lastTransforms=null;
    function reset(){solver=null;lastTransforms=null;}
    function checkpoint(){return {solver,saved:solver?.checkpoint(),transforms:lastTransforms?copy(lastTransforms):null};}
    function restore(saved){solver=saved.solver;if(solver)solver.restore(saved.saved);lastTransforms=saved.transforms;}
    function pose(transforms){
      if(!record(transforms)||Object.keys(transforms).length!==bones.size)return null;
      for(const b of bones){
        if(!Object.hasOwn(transforms,b))return null;
        const m=transforms[b];if(!record(m)||![m.a,m.b,m.c,m.d,m.e,m.f].every(finite)
          ||Math.abs(m.e)>10000||Math.abs(m.f)>10000
          ||Math.abs(m.a*m.a+m.b*m.b-1)>1e-6||Math.abs(m.c*m.c+m.d*m.d-1)>1e-6
          ||Math.abs(m.a*m.c+m.b*m.d)>1e-6||Math.abs(m.a*m.d-m.b*m.c-1)>1e-6)return null;
      }
      const vertices=authored.vertices.map((v,i)=>{
        let x=0,y=0;for(const w of bindings[i]){const m=transforms[w.bone];x+=(m.a*v.x+m.c*v.y+m.e)*w.weight;y+=(m.b*v.x+m.d*v.y+m.f)*w.weight;}
        return {x,y,pinned:v.pinned};
      });
      if(vertices.some(v=>!finite(v.x)||!finite(v.y)||Math.abs(v.x)>10000||Math.abs(v.y)>10000))return null;
      for(const [i,j] of authored.seams??[]){
        const a=vertices[i],b=vertices[j],gap=Math.hypot(a.x-b.x,a.y-b.y);
        if(gap<=1e-8)continue;
        if(authored.coupledSeams!==true||(a.pinned&&b.pinned))return null;
        const x=a.pinned?a.x:b.pinned?b.x:(a.x+b.x)/2,y=a.pinned?a.y:b.pinned?b.y:(a.y+b.y)/2;
        if(Math.max(Math.hypot(x-a.x,y-a.y),Math.hypot(x-b.x,y-b.y))>material.maxDisplacement)return null;
        if(!a.pinned){a.x=x;a.y=y;}if(!b.pinned){b.x=x;b.y=y;}
      }
      if(authored.triangles.some((t,i)=>area(...t.map(j=>vertices[j]))/restAreas[i]<.2))return null;
      // The skeletal pose itself must fit the authored fabric stretch budget.
      if(edges.some(({i,j,length})=>Math.abs(Math.hypot(vertices[i].x-vertices[j].x,vertices[i].y-vertices[j].y)/length-1)>material.maxStretch+1e-8))return null;
      return vertices;
    }
    function step(input){
      if(!record(input)||![input.dt,input.x,input.y].every(finite)||input.dt<0||input.dt>.1
        ||Math.abs(input.x)>1||Math.abs(input.y)>1)return {ok:false,error:'invalid_bound_mesh_input'};
      const target=pose(input.transforms);
      if(!target){reset();return {ok:false,error:'invalid_garment_pose'};}
      // Express the moving pose in a root-translated coordinate system. Each
      // free vertex transports its spring offsets by the weighted bone rotation
      // delta; fixed vertices always take the authored current attachment.
      const root=input.transforms[rootBone],previous=lastTransforms;
      const sameRelative=previous&&[...bones].every(b=>{
        const a=previous[b],p=previous[rootBone],m=input.transforms[b];
        return ['a','b','c','d'].every(k=>Math.abs(m[k]-a[k])<1e-8)
          &&Math.abs((m.e-root.e)-(a.e-p.e))<1e-8&&Math.abs((m.f-root.f)-(a.f-p.f))<1e-8;
      });
      const local=target.map(v=>({...v,x:v.x-root.e,y:v.y-root.f}));
      if(local.some(v=>Math.abs(v.x)>10000||Math.abs(v.y)>10000)){reset();return {ok:false,error:'invalid_garment_pose'};}
      if(input.colliders!==undefined&&!Array.isArray(input.colliders))return {ok:false,error:'invalid_mesh_collider'};
      const raw=input.colliders??[];
      if(raw.length>64||raw.some(c=>!garmentCollider(c)))return {ok:false,error:'invalid_mesh_collider'};
      const colliders=raw.map(c=>c.kind==='capsule'?
        {kind:'capsule',ax:c.ax-root.e,ay:c.ay-root.f,bx:c.bx-root.e,by:c.by-root.f,radius:c.radius,resolveEdges:c.resolveEdges}:
        {x:c.x-root.e,y:c.y-root.f,radius:c.radius,surface:c.surface,resolveEdges:c.resolveEdges});
      if(colliders.some(c=>!garmentCollider(c)))return {ok:false,error:'invalid_mesh_collider'};
      if(!solver)solver=createMeshSolver(authored,material);
      const rotations=bindings.map(weights=>{
        if(!previous)return {c:1,s:0};
        let c=0,s=0;for(const w of weights){const a=previous[w.bone],m=input.transforms[w.bone];
          c+=w.weight*(m.a*a.a+m.b*a.b);s+=w.weight*(m.b*a.a-m.a*a.b);}
        const n=Math.hypot(c,s);return n>1e-8?{c:c/n,s:s/n}:{c:1,s:0};
      });
      if(!sameRelative)solver.retarget(local,rotations);
      const q=solver.step({dt:input.dt,x:input.x,y:input.y,colliders,vertexLoads:input.vertexLoads});
      if(!q.ok){reset();return q;}
      const result=q.vertices.map((v,i)=>target[i].pinned?{x:target[i].x,y:target[i].y}:{x:v.x+root.e,y:v.y+root.f});
      // Check combined skeletal and physical deformation against original mesh.
      const strain=Math.max(...edges.map(({i,j,length})=>Math.abs(Math.hypot(result[i].x-result[j].x,result[i].y-result[j].y)/length-1)));
      if(strain>material.maxStretch+1e-5||(authored.seams??[]).some(([i,j])=>Math.hypot(result[i].x-result[j].x,result[i].y-result[j].y)>1e-5)||authored.triangles.some((t,i)=>area(...t.map(j=>result[j]))/restAreas[i]<.2)){
        reset();return {ok:false,error:'bound_mesh_constraints_unsatisfied'};
      }
      lastTransforms=copy(input.transforms);
      return {ok:true,vertices:result,maxEdgeStrain:strain,rebased:!sameRelative,transported:!!previous&&!sameRelative};
    }
    function planPose(from,to){
      if(!from||!pose(to))return null;
      const deltas=[...bones].map(b=>{const a=from[b],m=to[b],angle=Math.atan2(m.b*a.a-m.a*a.b,m.a*a.a+m.b*a.b);
        return {b,a,m,angle};});
      const steps=Math.max(1,...deltas.map(({a,m,angle})=>Math.max(Math.ceil(Math.abs(angle)/(Math.PI/36)),Math.ceil(Math.hypot(m.e-a.e,m.f-a.f)/4))));
      return {steps,at:u=>({transforms:u===1?to:Object.fromEntries(deltas.map(({b,a,m,angle})=>{
        const theta=Math.atan2(a.b,a.a)+angle*u,c=Math.cos(theta),s=Math.sin(theta);
        return [b,{a:c,b:s,c:-s,d:c,e:a.e+(m.e-a.e)*u,f:a.f+(m.f-a.f)*u}];
      }))})};
    }
    return garmentSweepGuard({step,reset,checkpoint,restore},authored.triangles,planPose);
  }
  // Host-owned clock adapter: no RAF, no guessed bones, and no stale geometry
  // returned for a rejected pose. Authored mesh bindings remain mandatory.
  function createGarmentFrameController(mesh,material,boneIds){
    const solver=createBoundGarmentMesh(mesh,material,boneIds);
    let session=null,lastTime=null,lastSequence=null,highestSession=-1;
    function begin(id){
      if(!Number.isSafeInteger(id)||id<0||id<=highestSession)return false;
      solver.reset();session=id;highestSession=id;lastTime=null;lastSequence=null;return true;
    }
    function stop(){solver.reset();session=null;lastTime=null;lastSequence=null;}
    function update(frame){
      const reject=error=>({ok:false,error});
      if(session===null||!record(frame)||frame.session!==session)return reject('garment_frame_session');
      const {sequence,time,x,y}=frame;
      if(!Number.isSafeInteger(sequence)||sequence<0||!Number.isFinite(time)||time<0||![x,y].every(Number.isFinite)||Math.abs(x)>1||Math.abs(y)>1)return reject('invalid_garment_frame');
      if(lastSequence!==null&&(sequence<=lastSequence||time<=lastTime))return reject('stale_garment_frame');
      const dt=lastTime===null?0:time-lastTime;
      if(dt>.1000000001)return reject('garment_frame_gap');
      if(!Array.isArray(frame.colliders)||frame.colliders.length>64)return reject('invalid_mesh_collider');
      // Stable identities, rather than caller ordering, define the swept pairing.
      const checked=frame.colliders.map(garmentCollider);
      if(checked.some(c=>!c||c.id===undefined)||new Set(checked.map(c=>c.id)).size!==checked.length)return reject('invalid_mesh_collider_identity');
      const colliders=[...frame.colliders].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
      const q=solver.step({dt:Math.min(dt,.1),x,y,transforms:frame.transforms,colliders,vertexLoads:frame.vertexLoads,synchronizedSubsteps:frame.synchronizedSubsteps,continuousCollision:true,adaptiveMovement:true});
      if(!q.ok)return q;
      lastSequence=sequence;lastTime=time;
      return {...q,session,sequence,time};
    }
    function status(){return {session,lastSequence,lastTime};}
    return Object.freeze({begin,stop,update,status});
  }
  // Adapter for the painted renderer's evaluated rig-space snapshot. Geometry
  // is authored in bind space, not inferred from pixels or joint distances.
  function createSkeletalGarmentController(mesh,material,boneIds,regions){
    const known=new Set(['Root','Pelvis','Spine','Chest',...['L','R'].flatMap(side=>['Shoulder','Elbow','Wrist','Hip','Knee','Ankle'].map(k=>k+side))]);
    const binding=ids(boneIds,'skeletal_garment_bones');
    if([...binding].some(b=>!known.has(b)))fail('skeletal_garment_bones');
    if(!Array.isArray(regions)||!regions.length||regions.length>64)fail('skeletal_garment_regions');
    const endpoint=p=>record(p)&&known.has(p.bone)&&[p.x,p.y].every(v=>Number.isFinite(v)&&Math.abs(v)<=10000);
    const names=new Set();
    const authored=regions.map(r=>{
      if(!record(r)||!id(r.id)||names.has(r.id)||!endpoint(r.a)||!endpoint(r.b)||!Number.isFinite(r.radius)||r.radius<=0||r.radius>10000||
        (r.resolveEdges!==undefined&&typeof r.resolveEdges!=='boolean'))fail('skeletal_garment_region');
      names.add(r.id);return copy(r);
    });
    const required=new Set([...binding,...authored.flatMap(r=>[r.a.bone,r.b.bone])]);
    const controller=createGarmentFrameController(mesh,material,boneIds);
    const rigid=m=>record(m)&&['a','b','c','d','e','f'].every(k=>Number.isFinite(m[k]))&&
      Math.abs(m.a*m.a+m.b*m.b-1)<=1e-6&&Math.abs(m.c*m.c+m.d*m.d-1)<=1e-6&&
      Math.abs(m.a*m.c+m.b*m.d)<=1e-6&&Math.abs(m.a*m.d-m.b*m.c-1)<=1e-6;
    function update(snapshot,clock){
      if(!record(snapshot)||snapshot.space!=='rig-canvas-before-scene-composite'||!Number.isSafeInteger(snapshot.sequence)||snapshot.sequence<0||
        !record(snapshot.transforms)||!Array.isArray(snapshot.unsupported)||snapshot.unsupported.some(b=>typeof b!=='string')||!record(clock))return {ok:false,error:'invalid_skeletal_garment_frame'};
      for(const b of required)if(snapshot.unsupported.includes(b)||!Object.hasOwn(snapshot.transforms,b)||!rigid(snapshot.transforms[b]))return {ok:false,error:'unsupported_garment_bone',bone:b};
      const project=p=>{const m=snapshot.transforms[p.bone];return {x:m.a*p.x+m.c*p.y+m.e,y:m.b*p.x+m.d*p.y+m.f};};
      const colliders=authored.map(r=>{const a=project(r.a),b=project(r.b);return {kind:'capsule',id:r.id,ax:a.x,ay:a.y,bx:b.x,by:b.y,radius:r.radius,resolveEdges:r.resolveEdges??false};});
      const transforms=Object.fromEntries([...binding].map(b=>[b,{...snapshot.transforms[b]}]));
      const q=controller.update({session:clock.session,time:clock.time,x:clock.x,y:clock.y,sequence:snapshot.sequence,transforms,colliders,vertexLoads:clock.vertexLoads,synchronizedSubsteps:clock.synchronizedSubsteps});
      return q.ok?{...q,space:snapshot.space,colliders}:q;
    }
    return Object.freeze({begin:controller.begin,stop:controller.stop,status:controller.status,update});
  }
  // Admission contract for reviewed artwork and calibrated geometry.
  // The trusted host must verify bytes and review receipts before calling.
  // bindingSha256 identifies the canonical binding payload excluding that field.
  function createCalibratedGarmentController(binding,receipt){
    const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
    const keys=['shoulderL','elbowL','wristL','shoulderR','elbowR','wristR','hipL','kneeL','ankleL','hipR','kneeR','ankleR'];
    const anchorsValid=a=>record(a)&&Object.keys(a).length===keys.length&&keys.every(k=>Object.hasOwn(a,k)&&record(a[k])&&Number.isFinite(a[k].x)&&Number.isFinite(a[k].y)&&a[k].x>=0&&a[k].x<=700&&a[k].y>=0&&a[k].y<=1000);
    const sameAnchors=(a,b)=>anchorsValid(a)&&anchorsValid(b)&&keys.every(k=>a[k].x===b[k].x&&a[k].y===b[k].y);
    if(!record(binding)||binding.schema!=='zoe-garment-binding-v1'||binding.space!=='rig-canvas-before-scene-composite'||!id(binding.garmentId)||!sha(binding.artworkSha256)||!sha(binding.rigSha256)||!sha(binding.bindingSha256)||!anchorsValid(binding.bindAnchors))fail('calibrated_garment_binding');
    if(!record(receipt)||receipt.garmentId!==binding.garmentId||receipt.artworkSha256!==binding.artworkSha256||receipt.rigSha256!==binding.rigSha256||receipt.bindingSha256!==binding.bindingSha256||receipt.artworkBytesVerified!==true||receipt.rigBytesVerified!==true||receipt.bindingBytesVerified!==true||receipt.independentArtworkReviewed!==true||receipt.bindGeometryReviewed!==true)fail('calibrated_garment_receipt');
    const saved=copy(binding.bindAnchors);
    const controller=createSkeletalGarmentController(binding.mesh,binding.material,binding.boneIds,binding.regions);
    function update(snapshot,clock){
      if(!sameAnchors(snapshot?.bindAnchors,saved))return {ok:false,error:'garment_calibration_mismatch'};
      return controller.update(snapshot,clock);
    }
    return Object.freeze({begin:controller.begin,stop:controller.stop,status:controller.status,update});
  }
  // Deterministic JSON for the semantic binding digest. The top-level digest
  // field is omitted to avoid a self-referential hash. Raw file bytes have a
  // separate digest in the detached, trusted review record.
  function canonicalGarmentBinding(binding){
    if(!record(binding))fail('calibrated_garment_binding');
    const encode=value=>Array.isArray(value)?'['+value.map(encode).join(',')+']':
      record(value)?'{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+encode(value[k])).join(',')+'}':JSON.stringify(value);
    return encode(Object.fromEntries(Object.entries(binding).filter(([k])=>k!=='bindingSha256')));
  }
  async function loadCalibratedGarmentController(bytes,review,platform=null){
    const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
    if(!record(review)||!id(review.garmentId)||!['artworkSha256','rigSha256','bindingSha256','bindingFileSha256'].every(k=>sha(review[k]))||review.independentArtworkReviewed!==true||review.bindGeometryReviewed!==true)fail('garment_review_record');
    const approved=copy(review);
    if(!record(bytes))fail('garment_asset_bytes');
    const take=(v,max)=>{if(!(v instanceof Uint8Array)||!v.byteLength||v.byteLength>max)fail('garment_asset_bytes');return new Uint8Array(v);};
    const art=take(bytes.artworkBytes,32*1024*1024),rig=take(bytes.rigBytes,16*1024*1024),raw=take(bytes.bindingBytes,1024*1024);
    const runtime=platform??{subtle:globalThis.crypto?.subtle,Encoder:globalThis.TextEncoder,Decoder:globalThis.TextDecoder};
    if(typeof runtime.subtle?.digest!=='function'||typeof runtime.Encoder!=='function'||typeof runtime.Decoder!=='function')fail('garment_verification_unavailable');
    const digest=async v=>{const hash=new Uint8Array(await runtime.subtle.digest('SHA-256',v));if(hash.length!==32)fail('garment_verification_unavailable');return Array.from(hash,b=>b.toString(16).padStart(2,'0')).join('');};
    const hashes=await Promise.all([digest(art),digest(rig),digest(raw)]);
    if(hashes[0]!==approved.artworkSha256||hashes[1]!==approved.rigSha256||hashes[2]!==approved.bindingFileSha256)fail('garment_asset_digest_mismatch');
    let binding;try{binding=JSON.parse(new runtime.Decoder('utf-8',{fatal:true}).decode(raw));}catch{fail('garment_binding_json');}
    if(!record(binding)||binding.bindingSha256!==approved.bindingSha256)fail('garment_binding_digest_mismatch');
    const semantic=await digest(new runtime.Encoder().encode(canonicalGarmentBinding(binding)));
    if(semantic!==approved.bindingSha256)fail('garment_binding_digest_mismatch');
    return createCalibratedGarmentController(binding,{...approved,artworkBytesVerified:true,rigBytesVerified:true,bindingBytesVerified:true});
  }
  // Authoring-only topology from a decoded transparent garment overlay.
  // Occupied grid cells bound the visible alpha; the original texture masks
  // subcell transparency. Never infer anatomy, weights or pin approval.
  function prepareGarmentMeshDraft(input){
    if(!record(input))fail('garment_draft_input');
    const {rgba,width,height,x=0,y=0,cellSize=16}=input;
    if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>2048||height>2048||
      !(rgba instanceof Uint8Array||rgba instanceof Uint8ClampedArray)||rgba.length!==width*height*4||
      ![x,y].every(v=>Number.isFinite(v)&&Math.abs(v)<=10000)||Math.abs(x+width)>10000||Math.abs(y+height)>10000||
      !Number.isInteger(cellSize)||cellSize<4||cellSize>128)fail('garment_draft_input');
    let minX=width,minY=height,maxX=-1,maxY=-1,count=0;
    for(let j=0;j<height;j++)for(let i=0;i<width;i++)if(rgba[(j*width+i)*4+3]){
      minX=Math.min(minX,i);minY=Math.min(minY,j);maxX=Math.max(maxX,i);maxY=Math.max(maxY,j);count++;
    }
    if(!count)fail('garment_draft_empty');
    const vertices=[],triangles=[],lookup=new Map(),edges=new Map();
    const vertex=(px,py)=>{const k=px+':'+py;if(!lookup.has(k)){
      lookup.set(k,vertices.length);vertices.push({x:x+px,y:y+py,u:px/width,v:py/height,pinned:null,weights:[]});
    }return lookup.get(k);};
    const triangle=(a,b,c)=>{triangles.push([a,b,c]);for(const [i,j] of [[a,b],[b,c],[c,a]]){const k=i<j?i+':'+j:j+':'+i;const old=edges.get(k);if(old)old.count++;else edges.set(k,{i,j,count:1});}};
    for(let py=minY;py<=maxY;py+=cellSize)for(let px=minX;px<=maxX;px+=cellSize){
      const right=Math.min(px+cellSize,maxX+1),bottom=Math.min(py+cellSize,maxY+1);let occupied=false;
      for(let j=py;j<bottom&&!occupied;j++)for(let i=px;i<right;i++)if(rgba[(j*width+i)*4+3]){occupied=true;break;}
      if(!occupied)continue;
      const a=vertex(px,py),b=vertex(right,py),c=vertex(right,bottom),d=vertex(px,bottom);
      triangle(a,b,c);triangle(a,c,d);
      if(vertices.length>512||triangles.length>1024)fail('garment_draft_mesh_budget');
    }
    return {schema:'zoe-garment-mesh-draft-v1',space:'rig-canvas-before-scene-composite',status:'authoring-only',productionReady:false,
      texture:{width,height,x,y},alphaBounds:{x:minX,y:minY,w:maxX-minX+1,h:maxY-minY+1},visiblePixels:count,cellSize,vertices,triangles,
      boundaryEdges:[...edges.values()].filter(e=>e.count===1).map(({i,j})=>[i,j]),
      required:['review independent artwork','author pin and skeletal weights','review seams and collision regions','validate rendered deformation']};
  }
  // Explicit authoring anchors; geodesic weights never cross disconnected cloth.
  function prepareGarmentAttachmentDraft(draft, anchors) {
    if(!record(draft)||draft.schema!=='zoe-garment-mesh-draft-v1'||draft.space!=='rig-canvas-before-scene-composite'||draft.productionReady!==false||
      !Array.isArray(draft.vertices)||draft.vertices.length<3||draft.vertices.length>512||!Array.isArray(draft.triangles)||!draft.triangles.length||draft.triangles.length>1024||
      !Array.isArray(anchors)||!anchors.length||anchors.length>64)fail('garment_attachment_draft');
    const known=new Set(['Root','Pelvis','Spine','Chest',...['L','R'].flatMap(s=>['Shoulder','Elbow','Wrist','Hip','Knee','Ankle'].map(k=>k+s))]);
    const vertices=draft.vertices.map(v=>{
      if(!record(v)||![v.x,v.y,v.u,v.v].every(Number.isFinite)||Math.abs(v.x)>10000||Math.abs(v.y)>10000||v.u<0||v.u>1||v.v<0||v.v>1||v.pinned!==null||!Array.isArray(v.weights)||v.weights.length)fail('garment_attachment_vertex');
      return {x:v.x,y:v.y,u:v.u,v:v.v,pinned:false,weights:[]};
    });
    const n=vertices.length,adj=vertices.map(()=>new Map()),seen=new Set(),edgeCounts=new Map();
    const index=i=>Number.isInteger(i)&&i>=0&&i<n;
    const triangles=draft.triangles.map(t=>{
      if(!Array.isArray(t)||t.length!==3||!t.every(index)||new Set(t).size!==3)fail('garment_attachment_triangle');
      const key=[...t].sort((a,b)=>a-b).join(':');if(seen.has(key))fail('garment_attachment_triangle');seen.add(key);
      const [a,b,c]=t.map(i=>vertices[i]);if((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x)<1e-5)fail('garment_attachment_triangle');
      for(let k=0;k<3;k++){const i=t[k],j=t[(k+1)%3],d=Math.hypot(vertices[i].x-vertices[j].x,vertices[i].y-vertices[j].y);
        adj[i].set(j,d);adj[j].set(i,d);const e=i<j?i+':'+j:j+':'+i;edgeCounts.set(e,(edgeCounts.get(e)||0)+1);if(edgeCounts.get(e)>2)fail('garment_attachment_nonmanifold');}
      return [...t];
    });
    const pins=new Map(),sources=new Map();
    for(const a of anchors){
      if(!record(a)||!index(a.vertex)||!known.has(a.bone)||typeof a.pinned!=='boolean'||pins.has(a.vertex))fail('garment_attachment_anchor');
      pins.set(a.vertex,a);if(!sources.has(a.bone))sources.set(a.bone,[]);sources.get(a.bone).push(a.vertex);
    }
    const components=[],visited=new Set();
    for(let i=0;i<n;i++)if(!visited.has(i)){
      const group=[i];visited.add(i);
      for(let j=0;j<group.length;j++)for(const k of adj[group[j]].keys())if(!visited.has(k)){visited.add(k);group.push(k);}
      if(group.length<3||!group.some(k=>pins.get(k)?.pinned===true)||group.every(k=>pins.get(k)?.pinned===true))fail('garment_attachment_component');
      components.push(group);
    }
    const fields=[...sources].map(([bone,seeds])=>{
      const dist=Array(n).fill(Infinity),done=new Set();for(const i of seeds)dist[i]=0;
      for(let step=0;step<n;step++){let i=-1,best=Infinity;for(let j=0;j<n;j++)if(!done.has(j)&&dist[j]<best){i=j;best=dist[j];}
        if(i<0)break;done.add(i);for(const [j,d] of adj[i])if(best+d<dist[j])dist[j]=best+d;}
      return {bone,dist};
    });
    for(let i=0;i<n;i++){
      const a=pins.get(i);
      if(a){vertices[i].pinned=a.pinned;vertices[i].weights=[{bone:a.bone,weight:1}];continue;}
      const local=fields.filter(f=>Number.isFinite(f.dist[i])).sort((a,b)=>a.dist[i]-b.dist[i]||(a.bone<b.bone?-1:a.bone>b.bone?1:0)).slice(0,4);
      if(!local.length)fail('garment_attachment_component');
      const raw=local.map(f=>1/Math.max(1e-5,f.dist[i])**2),sum=raw.reduce((a,b)=>a+b,0);
      vertices[i].weights=local.map((f,j)=>({bone:f.bone,weight:raw[j]/sum}));
    }
    return {schema:'zoe-garment-attachment-draft-v1',space:draft.space,status:'authoring-only',productionReady:false,
      mesh:{vertices,triangles},boneIds:[...sources.keys()],components,
      boundaryEdges:[...edgeCounts].filter(([,c])=>c===1).map(([e])=>e.split(':').map(Number)),
      required:['review attachment landmarks and seam deformation','review collision regions and material','verify calibrated binding and rendered motion']};
  }

  // Explicit planar exclusion regions for cloth outside the body silhouette.
  // Do not infer body thickness, depth/occlusion or approval from landmarks.
  function prepareGarmentCollisionDraft(input){
    const definitions={
      shoulderL:[['Chest','chestL'],['ShoulderL','shoulderL']],
      shoulderR:[['Chest','chestR'],['ShoulderR','shoulderR']],
      underarmL:[['Chest','underarmL'],['ShoulderL','shoulderL']],
      underarmR:[['Chest','underarmR'],['ShoulderR','shoulderR']],
      upperArmL:[['ShoulderL','shoulderL'],['ElbowL','elbowL']],
      upperArmR:[['ShoulderR','shoulderR'],['ElbowR','elbowR']],
      forearmL:[['ElbowL','elbowL'],['WristL','wristL']],
      forearmR:[['ElbowR','elbowR'],['WristR','wristR']],
      chest:[['Chest','chestL'],['Chest','chestR']],
      abdomen:[['Spine','abdomenTop'],['Pelvis','abdomenBottom']],
      hips:[['HipL','hipL'],['HipR','hipR']],
      thighL:[['HipL','hipL'],['KneeL','kneeL']],
      thighR:[['HipR','hipR'],['KneeR','kneeR']]
    };
    if(!record(input)||input.space!=='rig-canvas-before-scene-composite'||!record(input.landmarks)||
       !record(input.radii)||!Array.isArray(input.selected)||!input.selected.length||
       input.selected.length>Object.keys(definitions).length||new Set(input.selected).size!==input.selected.length||
       input.selected.some(k=>typeof k!=='string'||!Object.hasOwn(definitions,k))||
       Object.keys(input.radii).length!==input.selected.length)fail('garment_collision_draft');
    const clearance=input.clearance??0;
    if(!Number.isFinite(clearance)||clearance<0||clearance>100)fail('garment_collision_clearance');
    const endpoint=([bone,key])=>{
      const p=Object.hasOwn(input.landmarks,key)?input.landmarks[key]:null;
      if(!record(p)||![p.x,p.y].every(Number.isFinite)||p.x<0||p.x>700||p.y<0||p.y>1000)fail('garment_collision_landmark');
      return {bone,x:p.x,y:p.y};
    };
    const regions=Object.keys(definitions).filter(k=>input.selected.includes(k)).map(id=>{
      const radius=Object.hasOwn(input.radii,id)?input.radii[id]:null;
      if(!Number.isFinite(radius)||radius<=0||radius>350||radius+clearance>350)fail('garment_collision_radius');
      const [a,b]=definitions[id].map(endpoint);
      if(Math.hypot(a.x-b.x,a.y-b.y)<1e-5)fail('garment_collision_degenerate');
      return {id,a,b,radius:radius+clearance,resolveEdges:true};
    });
    return {schema:'zoe-garment-collision-draft-v1',space:input.space,status:'authoring-only',productionReady:false,
      collisionModel:'planar-exclusion-only',clearance,regions,
      required:['review garment-specific silhouette exclusions','calibrate radii against actual artwork','validate overlapping fabric and depth separately','verify rendered motion and calibrated binding']};
  }

  // Authoring-only painter ordering for split clothing and hair. Overlap
  // relationships are explicit; this does not establish pixel coverage.
  function prepareGarmentDepthDraft(input){
    if(!record(input)||input.space!=='rig-canvas-before-scene-composite'||
      !Array.isArray(input.parts)||!input.parts.length||input.parts.length>128||
      !Array.isArray(input.overlaps)||input.overlaps.length>2048||
      !Array.isArray(input.poses)||!input.poses.length||input.poses.length>64)fail('garment_depth_draft');
    const parts=new Map();
    for(const p of input.parts){
      if(!record(p)||!id(p.id)||parts.has(p.id)||!['body','hair','garment'].includes(p.kind)||
        !Number.isSafeInteger(p.order)||Math.abs(p.order)>10000||
        (p.kind==='garment'&&(!id(p.garmentId)||!['front','rear','sleeve','panel'].includes(p.section))))fail('garment_depth_part');
      parts.set(p.id,{id:p.id,kind:p.kind,order:p.order,...(p.kind==='garment'?{garmentId:p.garmentId,section:p.section}:{})});
    }
    if(![...parts.values()].some(p=>p.kind==='body')||![...parts.values()].some(p=>p.kind==='garment'))fail('garment_depth_part');
    const key=(a,b)=>[a,b].sort().join(':');
    const overlaps=new Map();
    for(const pair of input.overlaps){
      if(!Array.isArray(pair)||pair.length!==2||pair[0]===pair[1]||!pair.every(k=>parts.has(k)))fail('garment_depth_overlap');
      const k=key(...pair);if(overlaps.has(k))fail('garment_depth_overlap');overlaps.set(k,pair);
    }
    const names=new Set();
    const poses=input.poses.map(p=>{
      if(!record(p)||!id(p.id)||names.has(p.id)||!Array.isArray(p.relations)||p.relations.length!==overlaps.size)fail('garment_depth_pose');
      names.add(p.id);
      const edges=new Map([...parts.keys()].map(k=>[k,[]])),incoming=new Map([...parts.keys()].map(k=>[k,0])),used=new Set();
      for(const r of p.relations){
        if(!record(r)||!parts.has(r.behind)||!parts.has(r.inFront)||r.behind===r.inFront)fail('garment_depth_relation');
        const k=key(r.behind,r.inFront);
        if(!overlaps.has(k)||used.has(k))fail('garment_depth_relation');
        used.add(k);edges.get(r.behind).push(r.inFront);incoming.set(r.inFront,incoming.get(r.inFront)+1);
      }
      const compare=(a,b)=>parts.get(a).order-parts.get(b).order||(a<b?-1:a>b?1:0);
      const queue=[...parts.keys()].filter(k=>incoming.get(k)===0).sort(compare),drawOrder=[];
      while(queue.length){
        const a=queue.shift();drawOrder.push(a);
        for(const b of edges.get(a)){incoming.set(b,incoming.get(b)-1);if(incoming.get(b)===0){queue.push(b);queue.sort(compare);}}
      }
      if(drawOrder.length!==parts.size)fail('garment_depth_cycle');
      return {id:p.id,drawOrder,relations:p.relations.map(r=>({behind:r.behind,inFront:r.inFront}))};
    });
    return {schema:'zoe-garment-depth-draft-v1',space:input.space,status:'authoring-only',productionReady:false,
      parts:[...parts.values()],poses,required:['review actual overlap pairs and alpha coverage','review order changes and silhouette at transitions','validate renderer masks and original body visibility','verify calibrated binding and rendered motion']};
  }

  // Audit rasterized, co-registered alpha planes in rig canvas space.
  // Masks affect garment alpha only; never erase or repaint source body pixels.
  function auditGarmentCoverage(input){
    if(!record(input)||!Number.isInteger(input.width)||!Number.isInteger(input.height)||
      input.width<1||input.height<1||input.width>2048||input.height>2048||
      !Array.isArray(input.layers)||!Array.isArray(input.targets))fail('garment_coverage_input');
    const n=input.width*input.height;
    const depth=prepareGarmentDepthDraft(input.depth);
    const pose=depth.poses.find(p=>p.id===input.poseId);
    if(!pose||input.layers.length!==depth.parts.length||n*input.layers.length>16777216||
      !input.targets.length||input.targets.length>depth.parts.length)fail('garment_coverage_budget_or_pose');
    const plane=a=>(a instanceof Uint8Array||a instanceof Uint8ClampedArray)&&a.length===n;
    const parts=new Map(depth.parts.map(p=>[p.id,p])),layers=new Map(),masked=[];
    for(const l of input.layers){
      const p=record(l)?parts.get(l.id):null;
      if(!p||layers.has(l.id)||!plane(l.alpha)||(l.mask!==undefined&&(p.kind!=='garment'||!plane(l.mask))))fail('garment_coverage_layer');
      const alpha=new Uint8Array(l.alpha);let clippedPixels=0;
      if(l.mask!==undefined)for(let i=0;i<n;i++){
        const a=Math.round(alpha[i]*l.mask[i]/255);if(a!==alpha[i])clippedPixels++;alpha[i]=a;
      }
      layers.set(l.id,alpha);
      if(p.kind==='garment')masked.push({id:l.id,alpha,clippedPixels});
    }
    const targets=new Map(),minCoverage=input.minCoverage??250,minBodyAlpha=input.minBodyAlpha??1;
    if(!Number.isInteger(minCoverage)||minCoverage<1||minCoverage>255||!Number.isInteger(minBodyAlpha)||minBodyAlpha<1||minBodyAlpha>255)fail('garment_coverage_threshold');
    for(const t of input.targets){
      if(!record(t)||parts.get(t.id)?.kind!=='body'||targets.has(t.id)||!plane(t.required)||
        !Array.isArray(t.garmentIds)||!t.garmentIds.length||new Set(t.garmentIds).size!==t.garmentIds.length||
        t.garmentIds.some(k=>parts.get(k)?.kind!=='garment'))fail('garment_coverage_target');
      const above=pose.drawOrder.slice(pose.drawOrder.indexOf(t.id)+1);
      targets.set(t.id,{required:t.required,garments:above.filter(k=>t.garmentIds.includes(k)),above,
        requiredPixels:0,coveredPixels:0,gapPixels:0,missingBodyPixels:0,hairOccludedGapPixels:0,visibleBodyGapPixels:0,gapMask:new Uint8Array(n)});
    }
    // Bound work for multiple body targets as well as the input layer planes.
    const work=n*[...targets.values()].reduce((s,t)=>s+t.above.length+t.garments.length+1,0);
    if(work>33554432)fail('garment_coverage_budget_or_pose');
    for(const [id,t] of targets){
      const body=layers.get(id);
      for(let i=0;i<n;i++){
        if(!t.required[i])continue;t.requiredPixels++;
        if(body[i]<minBodyAlpha){t.missingBodyPixels++;t.gapMask[i]=255;continue;}
        let garmentT=1;
        for(const k of t.garments)garmentT*=1-layers.get(k)[i]/255;
        if(255*(1-garmentT)+1e-9>=minCoverage){t.coveredPixels++;continue;}
        t.gapPixels++;t.gapMask[i]=255;
        let allT=1,hairT=1;
        for(const k of t.above){const trans=1-layers.get(k)[i]/255;allT*=trans;if(parts.get(k).kind==='hair')hairT*=trans;}
        if(255*(1-hairT)+1e-9>=minCoverage)t.hairOccludedGapPixels++;
        if(body[i]*allT>=1)t.visibleBodyGapPixels++;
      }
      if(!t.requiredPixels)fail('garment_coverage_empty_target');
    }
    const results=[...targets].map(([id,t])=>({id,requiredPixels:t.requiredPixels,coveredPixels:t.coveredPixels,gapPixels:t.gapPixels,
      missingBodyPixels:t.missingBodyPixels,hairOccludedGapPixels:t.hairOccludedGapPixels,visibleBodyGapPixels:t.visibleBodyGapPixels,gapMask:t.gapMask}));
    return {schema:'zoe-garment-coverage-audit-v1',space:depth.space,poseId:pose.id,width:input.width,height:input.height,
      status:'authoring-only',productionReady:false,passed:results.every(t=>!t.gapPixels&&!t.missingBodyPixels),
      drawOrder:[...pose.drawOrder],maskedGarments:masked,targets:results};
  }

  // Bounded CPU reference raster for authoring validation, not the live renderer.
  // Sample original alpha at interpolated UVs; never manufacture garment pixels.
  function rasterGarmentDraftAlpha(mesh,vertices,texture,width,height,budget){
    const alpha=new Uint8Array(width*height);
    for(const t of mesh.triangles){
      const [a,b,c]=t.map(i=>vertices[i]),[u,v,w]=t.map(i=>mesh.vertices[i]);
      const area=(b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);
      if(!Number.isFinite(area)||area<=1e-8)fail('garment_pipeline_raster_triangle');
      const x0=Math.max(0,Math.floor(Math.min(a.x,b.x,c.x))),x1=Math.min(width-1,Math.ceil(Math.max(a.x,b.x,c.x))-1);
      const y0=Math.max(0,Math.floor(Math.min(a.y,b.y,c.y))),y1=Math.min(height-1,Math.ceil(Math.max(a.y,b.y,c.y))-1);
      budget.left-=Math.max(0,x1-x0+1)*Math.max(0,y1-y0+1);
      if(budget.left<0)fail('garment_pipeline_raster_budget');
      for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
        const px=x+.5-a.x,py=y+.5-a.y;
        const wb=(px*(c.y-a.y)-py*(c.x-a.x))/area,wc=((b.x-a.x)*py-(b.y-a.y)*px)/area,wa=1-wb-wc;
        if(Math.min(wa,wb,wc)<-1e-9)continue;
        const tx=Math.min(texture.width-1,Math.max(0,Math.floor((wa*u.u+wb*v.u+wc*w.u)*texture.width)));
        const ty=Math.min(texture.height-1,Math.max(0,Math.floor((wa*u.v+wb*v.v+wc*w.v)*texture.height)));
        const i=y*width+x;
        alpha[i]=Math.max(alpha[i],texture.rgba[(ty*texture.width+tx)*4+3]);
      }
    }
    return alpha;
  }
  // Single-section authoring replay. Geometry and alpha originate from the
  // same texture and accepted skeletal frame; external body/hair planes
  // must be co-registered by the caller. Never issues production approval.
  function replayGarmentAuthoringPipeline(input){
    if(!record(input)||!id(input.partId)||!Number.isInteger(input.width)||!Number.isInteger(input.height)||
       input.width<1||input.height<1||input.width>2048||input.height>2048||
       !Array.isArray(input.frames)||!input.frames.length||input.frames.length>120)fail('garment_pipeline_input');
    const depth=prepareGarmentDepthDraft(input.depth);
    if(depth.parts.filter(p=>p.kind==='garment').length!==1||!depth.parts.some(p=>p.id===input.partId&&p.kind==='garment')||
       input.width*input.height*input.frames.length*depth.parts.length>16777216)fail('garment_pipeline_budget_or_part');
    const draft=prepareGarmentMeshDraft(input.texture);
    const texture={width:input.texture.width,height:input.texture.height,rgba:new Uint8Array(input.texture.rgba)};
    const attachment=prepareGarmentAttachmentDraft(draft,input.anchors);
    const collision=prepareGarmentCollisionDraft(input.collision);
    const controller=createSkeletalGarmentController(attachment.mesh,input.material,attachment.boneIds,collision.regions);
    controller.begin(1);
    const frames=[],budget={left:33554432};
    const report=(passed,failure=null)=>({schema:'zoe-garment-authoring-replay-v1',space:depth.space,status:'authoring-only',productionReady:false,
      passed,failure,prepared:{vertices:draft.vertices.length,triangles:draft.triangles.length,regions:collision.regions.length},frames});
    for(let i=0;i<input.frames.length;i++){
      const frame=input.frames[i];
      if(!record(frame)||!record(frame.snapshot)||!record(frame.clock)||!Array.isArray(frame.layers)||
        frame.layers.length!==depth.parts.length-1||frame.layers.some(l=>!record(l)||l.id===input.partId)||
        !Array.isArray(frame.targets)||frame.targets.some(t=>!record(t)||!Array.isArray(t.garmentIds)||!t.garmentIds.includes(input.partId)))fail('garment_pipeline_frame');
      const q=controller.update(frame.snapshot,{...frame.clock,session:1});
      if(!q.ok)return report(false,{index:i,stage:'physics',error:q.error});
      const alpha=rasterGarmentDraftAlpha(attachment.mesh,q.vertices,texture,input.width,input.height,budget);
      const coverage=auditGarmentCoverage({width:input.width,height:input.height,depth:input.depth,poseId:frame.poseId,
        layers:[...frame.layers,{id:input.partId,alpha,...(frame.mask===undefined?{}:{mask:frame.mask})}],targets:frame.targets,
        minCoverage:input.minCoverage,minBodyAlpha:input.minBodyAlpha});
      frames.push({index:i,sequence:q.sequence,substeps:q.substeps,maxEdgeStrain:q.maxEdgeStrain,
        coveragePassed:coverage.passed,targets:coverage.targets.map(({gapMask,...t})=>t)});
      if(!coverage.passed)return report(false,{index:i,stage:'coverage',error:'garment_coverage_failed'});
    }
    return report(true);
  }

  // Multi-section reference replay. A frame is reported only after every
  // independent solver, explicit inter-section seam and coverage audit passes.
  // Seam checks are endpoint checks, not a coupled cloth solver.

  // Explicit 2.5D layer envelopes. Positive depth points toward the viewer.
  // Conservative triangle overlap ignores alpha holes; no depth is inferred
  // from artwork and no physical contact correction is attempted here.
  function prepareGarmentInteractionDraft(depthInput,input){
    const depth=prepareGarmentDepthDraft(depthInput),parts=new Map(depth.parts.filter(p=>p.kind==='garment').map(p=>[p.id,p]));
    if(!record(input)||!record(input.thickness)||Object.keys(input.thickness).length!==parts.size||
      !Array.isArray(input.pairs)||!input.pairs.length||input.pairs.length>120||
      !record(input.poseDepths)||Object.keys(input.poseDepths).length!==depth.poses.length)fail('garment_interaction_input');
    const thickness=new Map();
    for(const k of parts.keys()){
      const t=Object.hasOwn(input.thickness,k)?input.thickness[k]:null;
      if(!Number.isFinite(t)||t<=0||t>100)fail('garment_interaction_thickness');
      thickness.set(k,t);
    }
    const seen=new Set(),pairs=input.pairs.map(p=>{
      if(!record(p)||!parts.has(p.inner)||!parts.has(p.outer)||p.inner===p.outer||
        parts.get(p.inner).garmentId===parts.get(p.outer).garmentId||
        !Number.isFinite(p.clearance)||p.clearance<0||p.clearance>100||
        !Number.isFinite(p.maxCompression)||p.maxCompression<0||p.maxCompression>Math.min(thickness.get(p.inner),thickness.get(p.outer))*.5)
        fail('garment_interaction_pair');
      const k=[p.inner,p.outer].sort().join(':');if(seen.has(k))fail('garment_interaction_pair');seen.add(k);
      return {inner:p.inner,outer:p.outer,clearance:p.clearance,maxCompression:p.maxCompression};
    });
    const poses=depth.poses.map(p=>{
      const values=Object.hasOwn(input.poseDepths,p.id)?input.poseDepths[p.id]:null;
      if(!record(values)||Object.keys(values).length!==parts.size||[...parts.keys()].some(k=>!Object.hasOwn(values,k)||!Number.isFinite(values[k])||Math.abs(values[k])>10000))fail('garment_interaction_depth');
      return {id:p.id,depths:Object.fromEntries([...parts.keys()].map(k=>[k,values[k]])),drawOrder:[...p.drawOrder]};
    });
    return {schema:'zoe-garment-interaction-draft-v1',space:depth.space,status:'authoring-only',productionReady:false,
      model:'constant-section-depth-envelope',thickness:Object.fromEntries(thickness),pairs,poses};
  }
  // Separating axis theorem for positive-area overlap of two valid triangles.
  // Shared edges alone are not treated as overlapping fabric surfaces.
  function garmentTriangleOverlap(a,b){
    for(const t of [a,b])for(let i=0;i<3;i++){
      const p=t[i],q=t[(i+1)%3],dx=q.x-p.x,dy=q.y-p.y,len=Math.hypot(dx,dy);
      if(len<1e-8)fail('garment_interaction_degenerate');
      const project=v=>(-dy*v.x+dx*v.y)/len;
      const x=a.map(project),y=b.map(project);
      if(Math.min(Math.max(...x),Math.max(...y))-Math.max(Math.min(...x),Math.min(...y))<=1e-8)return false;
    }
    return true;
  }

  // Clip projected triangles, then evaluate the affine depth difference at
  // every overlap polygon vertex. An affine minimum occurs at a vertex.
  function garmentOverlapPolygon(a,b){
    let poly=a.map(p=>({x:p.x,y:p.y}));
    for(let j=0;j<3&&poly.length;j++){
      const u=b[j],v=b[(j+1)%3],next=[];
      for(let i=0;i<poly.length;i++){
        const p=poly[i],q=poly[(i+1)%poly.length],dp=garmentCross(u,v,p),dq=garmentCross(u,v,q);
        if(dp>=0)next.push(p);
        if((dp<0&&dq>0)||(dp>0&&dq<0)){
          const t=dp/(dp-dq);next.push({x:p.x+(q.x-p.x)*t,y:p.y+(q.y-p.y)*t});
        }
      }
      poly=next;
    }
    return poly;
  }
  function garmentDepthAt(t,p){
    const area=garmentCross(t[0],t[1],t[2]);
    if(!Number.isFinite(area)||area<=1e-8)fail('garment_interaction_degenerate');
    const b=garmentCross(t[0],p,t[2])/area,c=garmentCross(t[0],t[1],p)/area;
    return (1-b-c)*t[0].z+b*t[1].z+c*t[2].z;
  }
  function garmentFrameDepthOffsets(raw,sections){
    if(!record(raw)||Object.keys(raw).length!==sections.size)fail('garment_interaction_vertex_depth');
    const offsets=new Map();
    for(const [k,s] of sections){
      const values=Object.hasOwn(raw,k)?raw[k]:null;
      if(!Array.isArray(values)||values.length!==s.attachment.mesh.vertices.length||
        Array.from(values).some(v=>!Number.isFinite(v)||Math.abs(v)>1000))fail('garment_interaction_vertex_depth');
      offsets.set(k,[...values]);
    }
    return offsets;
  }
  function checkGarmentInteractions(plan,poseId,sections,posed,budget,offsets=null){
    const pose=plan.poses.find(p=>p.id===poseId);if(!pose)fail('garment_interaction_pose');
    const stats=[];
    for(const p of plan.pairs){
      const geometry=k=>sections.get(k).attachment.mesh.triangles.map(t=>t.map(i=>({
        ...posed.get(k).vertices[i],z:pose.depths[k]+(offsets?.get(k)[i]??0)})));
      const a=geometry(p.inner),b=geometry(p.outer);
      budget.left-=a.length*b.length;if(budget.left<0)fail('garment_interaction_budget');
      let overlap=false,minimum=Infinity,samples=0;
      if(offsets){
        for(const u of a)for(const v of b)if(garmentTriangleOverlap(u,v)){
          overlap=true;
          const poly=garmentOverlapPolygon(u,v);
          if(poly.length<3)fail('garment_interaction_overlap_polygon');
          for(const point of poly){
            minimum=Math.min(minimum,garmentDepthAt(v,point)-garmentDepthAt(u,point));samples++;
          }
        }
      }else{
        outer:for(const u of a)for(const v of b)if(garmentTriangleOverlap(u,v)){overlap=true;break outer;}
      }
      const difference=offsets&&overlap?minimum:pose.depths[p.outer]-pose.depths[p.inner];
      const separation=difference-(plan.thickness[p.inner]+plan.thickness[p.outer])/2;
      const compression=Math.max(0,-separation);
      const ordered=pose.drawOrder.indexOf(p.inner)<pose.drawOrder.indexOf(p.outer)&&difference>0;
      const ok=!overlap||(ordered&&separation+1e-8>=p.clearance-p.maxCompression);
      const result={inner:p.inner,outer:p.outer,overlap,separation,compression,ok,...(offsets?{depthModel:'vertex-affine',overlapSamples:samples,minimumCenterDepth:overlap?minimum:null}:{})};stats.push(result);
      if(!ok)return {ok:false,error:ordered?'garment_interaction_clearance':'garment_interaction_depth_order',pair:result};
    }
    return {ok:true,pairs:stats};
  }

  // Bounded depth-only contact projection. Paired seam vertices share a
  // correction degree of freedom; pinned vertices never receive correction.
  function correctGarmentDepth(plan,poseId,sections,posed,seams,offsets,policy,budget,previous){
    const pose=plan.poses.find(p=>p.id===poseId);if(!pose)fail('garment_interaction_pose');
    const nodes=new Map(),groups=[];
    for(const [k,s] of sections)nodes.set(k,s.attachment.mesh.vertices.map((v,i)=>{
      const g={members:[{k,i}],pinned:v.pinned,delta:0};groups.push(g);return g;
    }));
    for(const [a,b] of seams){
      const u=nodes.get(a.partId)[a.vertex],v=nodes.get(b.partId)[b.vertex];
      if(Math.abs(pose.depths[a.partId]+offsets.get(a.partId)[a.vertex]-pose.depths[b.partId]-offsets.get(b.partId)[b.vertex])>1e-8)
        return {ok:false,error:'garment_depth_correction_seam'};
      u.members.push(...v.members);u.pinned||=v.pinned;nodes.get(b.partId)[b.vertex]=u;v.members=[];
    }
    for(const g of groups)if(g.members.length){
      g.lo=g.pinned?0:-policy.maxCorrection;g.hi=g.pinned?0:policy.maxCorrection;
      for(const {k,i} of g.members)if(previous){
        const p=previous.get(k)[i];g.lo=Math.max(g.lo,p-policy.maxFrameChange);g.hi=Math.min(g.hi,p+policy.maxFrameChange);
      }
      if(g.lo>g.hi)return {ok:false,error:'garment_depth_correction_rate'};
      g.delta=Math.max(g.lo,Math.min(g.hi,0));
    }
    const constraints=[];
    const weights=(t,p)=>{
      const area=garmentCross(t[0],t[1],t[2]);if(area<=1e-8)fail('garment_interaction_degenerate');
      const b=garmentCross(t[0],p,t[2])/area,c=garmentCross(t[0],t[1],p)/area;return [1-b-c,b,c];
    };
    for(const p of plan.pairs){
      const geometry=k=>sections.get(k).attachment.mesh.triangles.map(t=>t.map(i=>({...posed.get(k).vertices[i],z:pose.depths[k]+offsets.get(k)[i],group:nodes.get(k)[i]})));
      const a=geometry(p.inner),b=geometry(p.outer);budget.left-=a.length*b.length;if(budget.left<0)fail('garment_interaction_budget');
      for(const u of a)for(const v of b)if(garmentTriangleOverlap(u,v)){
        if(pose.drawOrder.indexOf(p.inner)>=pose.drawOrder.indexOf(p.outer))return {ok:false,error:'garment_interaction_depth_order'};
        const poly=garmentOverlapPolygon(u,v);if(poly.length<3)fail('garment_interaction_overlap_polygon');
        for(const point of poly){
          const base=garmentDepthAt(v,point)-garmentDepthAt(u,point);
          const required=Math.max(1e-6,(plan.thickness[p.inner]+plan.thickness[p.outer])/2+p.clearance-p.maxCompression);
          const terms=new Map();
          for(const [tri,sign] of [[u,-1],[v,1]]){const w=weights(tri,point);tri.forEach((t,j)=>terms.set(t.group,(terms.get(t.group)??0)+sign*w[j]));}
          constraints.push({base,required,terms:[...terms].filter(([g,w])=>!g.pinned&&Math.abs(w)>1e-10)});
          if(constraints.length>32768)fail('garment_depth_correction_budget');
        }
      }
    }
    let iterations=0;
    for(;iterations<policy.iterations;iterations++){
      let changed=false;
      for(const c of constraints){
        const deficit=c.required-c.base-c.terms.reduce((n,[g,w])=>n+w*g.delta,0);if(deficit<=1e-8)continue;
        const active=c.terms.filter(([g,w])=>w>0?g.delta<g.hi-1e-10:g.delta>g.lo+1e-10),norm=active.reduce((n,[,w])=>n+w*w,0);if(norm<=1e-12)continue;
        for(const [g,w] of active){const next=Math.max(g.lo,Math.min(g.hi,g.delta+deficit*w/norm));changed||=Math.abs(next-g.delta)>1e-12;g.delta=next;}
      }
      if(!changed)break;
    }
    if(constraints.some(c=>c.base+c.terms.reduce((n,[g,w])=>n+w*g.delta,0)<c.required-1e-8))return {ok:false,error:'garment_depth_correction_unsatisfied'};
    const delta=new Map(),corrected=new Map();let maxCorrection=0,changedVertices=0,maxFrameChange=0,maxPinnedCorrection=0;
    for(const [k,items] of nodes){
      const d=items.map(g=>g.delta);delta.set(k,d);corrected.set(k,offsets.get(k).map((v,i)=>v+d[i]));
      for(let i=0;i<d.length;i++){maxCorrection=Math.max(maxCorrection,Math.abs(d[i]));if(Math.abs(d[i])>1e-8)changedVertices++;
        if(items[i].pinned)maxPinnedCorrection=Math.max(maxPinnedCorrection,Math.abs(d[i]));
        if(previous)maxFrameChange=Math.max(maxFrameChange,Math.abs(d[i]-previous.get(k)[i]));}
    }
    return {ok:true,offsets:corrected,delta,stats:{constraints:constraints.length,iterations,changedVertices,maxCorrection,maxFrameChange,maxPinnedCorrection}};
  }

  // Coarse tangential friction feedback for the reference replay. The next
  // accepted solver step receives bounded opposing loads, not a post-solve
  // vertex edit. Section centroid motion is a proxy for tangential slip.
  function garmentFrictionPolicy(raw,interaction){
    if(!interaction||!record(raw)||!record(raw.materials)||Object.keys(raw.materials).length!==Object.keys(interaction.thickness).length||
      !Number.isFinite(raw.normalGain)||raw.normalGain<=0||raw.normalGain>10||
      !Number.isFinite(raw.slipGain)||raw.slipGain<=0||raw.slipGain>10||
      !Number.isFinite(raw.staticSpeed)||raw.staticSpeed<=0||raw.staticSpeed>100||
      !Number.isFinite(raw.maxLoad)||raw.maxLoad<=0||raw.maxLoad>.5)fail('garment_friction_policy');
    const materials=new Map();
    for(const k of Object.keys(interaction.thickness)){
      const m=Object.hasOwn(raw.materials,k)?raw.materials[k]:null;
      if(!record(m)||![m.static,m.dynamic].every(Number.isFinite)||m.dynamic<0||m.static<m.dynamic||m.static>2)fail('garment_friction_material');
      materials.set(k,{static:m.static,dynamic:m.dynamic});
    }
    if(raw.mode!==undefined&&!['centroid','local'].includes(raw.mode))fail('garment_friction_policy');
    const stability=raw.stability;
    if(stability!==undefined&&(raw.mode!=='local'||!record(stability)||
      ![stability.enterCompression,stability.exitCompression,stability.speedHysteresis,stability.pressureTime,stability.maxRisePerSecond].every(Number.isFinite)||
      stability.exitCompression<0||stability.enterCompression<=stability.exitCompression||stability.enterCompression>10||
      stability.speedHysteresis<0||stability.speedHysteresis>.5||stability.pressureTime<=0||stability.pressureTime>1||
      stability.maxRisePerSecond<=0||stability.maxRisePerSecond>10))fail('garment_friction_stability');
    return {...raw,materials,stability:stability===undefined?null:{...stability}};
  }
  function garmentFrictionFeedback(policy,contact,posed,time,previous){
    const centroids=new Map(),loads=new Map(),pairs=[];
    for(const [k,q] of posed){
      const n=q.vertices.length;
      centroids.set(k,{x:q.vertices.reduce((s,v)=>s+v.x,0)/n,y:q.vertices.reduce((s,v)=>s+v.y,0)/n});
      loads.set(k,{x:0,y:0});
    }
    const dt=previous?time-previous.time:0;
    for(const p of contact.pairs){
      const key=p.inner+':'+p.outer;
      const active=p.overlap&&p.compression>1e-8;
      const old=previous?.active.has(key)&&dt>0;
      let vx=0,vy=0,magnitude=0,mode=active?'new-contact':'separated';
      if(active&&old){
        const a=centroids.get(p.inner),b=centroids.get(p.outer),u=previous.centroids.get(p.inner),v=previous.centroids.get(p.outer);
        vx=((b.x-a.x)-(v.x-u.x))/dt;vy=((b.y-a.y)-(v.y-u.y))/dt;
        const speed=Math.hypot(vx,vy),normal=Math.min(1,p.compression*policy.normalGain);
        const mi=policy.materials.get(p.inner),mo=policy.materials.get(p.outer);
        const staticLimit=Math.min(mi.static,mo.static)*normal,dynamicLimit=Math.min(mi.dynamic,mo.dynamic)*normal;
        const demand=speed*policy.slipGain;
        mode=speed<=policy.staticSpeed&&demand<=staticLimit?'stick':'slide';
        magnitude=Math.min(policy.maxLoad,mode==='stick'?demand:Math.min(demand,dynamicLimit));
        if(speed>1e-10){
          const x=vx/speed*magnitude,y=vy/speed*magnitude;
          loads.get(p.inner).x+=x;loads.get(p.inner).y+=y;loads.get(p.outer).x-=x;loads.get(p.outer).y-=y;
        }
      }
      pairs.push({inner:p.inner,outer:p.outer,active,mode,relativeSpeed:Math.hypot(vx,vy),load:magnitude});
    }
    // Global uniform scaling preserves pairwise opposite loads.
    const peak=Math.max(0,...[...loads.values()].map(v=>Math.hypot(v.x,v.y))),scale=peak>policy.maxLoad?policy.maxLoad/peak:1;
    for(const v of loads.values()){v.x*=scale;v.y*=scale;}
    return {time,centroids,loads,active:new Set(pairs.filter(p=>p.active).map(p=>p.inner+':'+p.outer)),pairs:pairs.map(p=>({...p,load:p.load*scale}))};
  }

  // One quadrature point per overlapping triangle pair. At the current
  // point, compare the motion of the same barycentric material coordinates
  // in the previous accepted frame, not the motion of the overlap polygon.
  function garmentLocalFriction(policy,plan,poseId,sections,posed,offsets,time,previous,budget){
    const pose=plan.poses.find(p=>p.id===poseId),positions=new Map(),loads=new Map(),active=new Set(),pairs=[],patchState=new Map();
    for(const [k,q] of posed){positions.set(k,q.vertices.map(v=>({...v})));loads.set(k,q.vertices.map(()=>({x:0,y:0})));}
    const dt=previous?time-previous.time:0;
    const weights=(t,p)=>{const a=garmentCross(t[0],t[1],t[2]);if(a<=1e-8)fail('garment_interaction_degenerate');
      const b=garmentCross(t[0],p,t[2])/a,c=garmentCross(t[0],t[1],p)/a;return [1-b-c,b,c];};
    for(const pair of plan.pairs){
      const inner=pair.inner,outer=pair.outer,triA=sections.get(inner).attachment.mesh.triangles,triB=sections.get(outer).attachment.mesh.triangles;
      budget.left-=triA.length*triB.length;if(budget.left<0)fail('garment_interaction_budget');
      let contacts=0,stick=0,slide=0,newContacts=0,maxCompression=0,maxSpeed=0,transitions=0,maxRise=0,maxPatchLoad=0,released=0;
      const geom=(k,t)=>t.map(i=>({...positions.get(k)[i],z:pose.depths[k]+(offsets?.get(k)[i]??0)}));
      const patches=[];
      for(let i=0;i<triA.length;i++)for(let j=0;j<triB.length;j++){
        const a=geom(inner,triA[i]),b=geom(outer,triB[j]);if(!garmentTriangleOverlap(a,b))continue;
        const poly=garmentOverlapPolygon(a,b);if(poly.length<3)fail('garment_interaction_overlap_polygon');
        const point={x:poly.reduce((n,p)=>n+p.x,0)/poly.length,y:poly.reduce((n,p)=>n+p.y,0)/poly.length};
        const compression=Math.max(0,(plan.thickness[inner]+plan.thickness[outer])/2-(garmentDepthAt(b,point)-garmentDepthAt(a,point)));
        const key=inner+':'+outer+':'+i+':'+j,stable=policy.stability,old=previous?.patchState?.get(key);
        const threshold=stable?(old?stable.exitCompression:stable.enterCompression):1e-8;
        if(compression<=Math.max(threshold,1e-8))continue;
        active.add(key);contacts++;maxCompression=Math.max(maxCompression,compression);
        const pressure=stable?Math.min(compression,(old?.pressure??0)+(compression-(old?.pressure??0))*(1-Math.exp(-Math.max(dt,0)/stable.pressureTime))):compression;
        if(!previous?.active.has(key)||dt<=0){newContacts++;patchState.set(key,{pressure,mode:'new-contact',magnitude:0,x:0,y:0});continue;}
        const wa=weights(a,point),wb=weights(b,point);
        const motion=(k,t,w)=>t.reduce((v,index,n)=>{const p=positions.get(k)[index],q=previous.positions.get(k)[index];return {x:v.x+w[n]*(p.x-q.x)/dt,y:v.y+w[n]*(p.y-q.y)/dt};},{x:0,y:0});
        const u=motion(inner,triA[i],wa),v=motion(outer,triB[j],wb),dx=v.x-u.x,dy=v.y-u.y,speed=Math.hypot(dx,dy);
        maxSpeed=Math.max(maxSpeed,speed);
        const mi=policy.materials.get(inner),mo=policy.materials.get(outer),normal=Math.min(1,pressure*policy.normalGain),demand=speed*policy.slipGain;
        const speedLimit=policy.staticSpeed*(stable?(old?.mode==='stick'?1+stable.speedHysteresis:old?.mode==='slide'?1-stable.speedHysteresis:1):1);
        const sticking=speed<=speedLimit&&demand<=Math.min(mi.static,mo.static)*normal;
        const mode=sticking?'stick':'slide';
        if(sticking)stick++;else slide++;
        if(old&&old.mode!=='new-contact'&&old.mode!==mode)transitions++;
        let magnitude=Math.min(policy.maxLoad,sticking?demand:Math.min(demand,Math.min(mi.dynamic,mo.dynamic)*normal));
        const nx=speed>1e-10?dx/speed:0,ny=speed>1e-10?dy/speed:0;
        if(stable){
          // Immediate release on separation, reversal or a reduced physical cap.
          // Limit increases only: never retain a force that aids sliding.
          const base=old&&nx*old.x+ny*old.y>0?old.magnitude:0;
          magnitude=Math.min(magnitude,base+stable.maxRisePerSecond*dt);
          maxRise=Math.max(maxRise,Math.max(0,magnitude-base));
        }
        patchState.set(key,{pressure,mode,magnitude,x:nx,y:ny});maxPatchLoad=Math.max(maxPatchLoad,magnitude);
        if(speed>1e-10)patches.push({a:triA[i],b:triB[j],wa,wb,x:nx*magnitude,y:ny*magnitude});
      }
      // Average patch loads to avoid contact-count amplification. Pinned
      // vertices receive no force; their reaction is absorbed by the host.
      for(const p of patches)for(const [k,t,w,sign] of [[inner,p.a,p.wa,1],[outer,p.b,p.wb,-1]])t.forEach((index,j)=>{
        if(sections.get(k).attachment.mesh.vertices[index].pinned)return;
        const l=loads.get(k)[index];l.x+=sign*p.x*w[j]/contacts;l.y+=sign*p.y*w[j]/contacts;
      });
      if(policy.stability&&previous)for(const key of previous.active)if(key.startsWith(inner+':'+outer+':')&&!active.has(key))released++;
      pairs.push({inner,outer,contacts,stick,slide,newContacts,maxCompression,maxSpeed,...(policy.stability?{transitions,maxRise,maxPatchLoad,released}: {})});
    }
    const peak=Math.max(0,...[...loads.values()].flat().map(v=>Math.hypot(v.x,v.y))),scale=peak>policy.maxLoad?policy.maxLoad/peak:1;
    for(const list of loads.values())for(const v of list){v.x*=scale;v.y*=scale;}
    return {time,positions,active,patchState,vertexLoads:loads,loads:new Map(),pairs};
  }

  // Conservative continuous certificate for linear interpolation of accepted
  // XY and depth endpoints. No claim about the actual nonlinear solver path.
  function garmentInteractionSweep(plan,sections,previous,current,policy,budget){
    const pose0=plan.poses.find(p=>p.id===previous.poseId),pose1=plan.poses.find(p=>p.id===current.poseId);
    if(!pose0||!pose1)fail('garment_interaction_pose');
    let intervals=0,trianglePairs=0,deepest=0;
    const mix=(a,b,t)=>({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,z:a.z+(b.z-a.z)*t});
    const tri=(state,pose,k,t)=>t.map(i=>({...state.posed.get(k).vertices[i],z:pose.depths[k]+(state.offsets?.get(k)[i]??0)}));
    for(const p of plan.pairs){
      const a=sections.get(p.inner).attachment.mesh.triangles,b=sections.get(p.outer).attachment.mesh.triangles;
      const ordered=[pose0,pose1].every(q=>q.drawOrder.indexOf(p.inner)<q.drawOrder.indexOf(p.outer));
      const required=Math.max(1e-6,(plan.thickness[p.inner]+plan.thickness[p.outer])/2+p.clearance-p.maxCompression);
      for(const ta of a)for(const tb of b){
        trianglePairs++;
        const a0=tri(previous,pose0,p.inner,ta),a1=tri(current,pose1,p.inner,ta),b0=tri(previous,pose0,p.outer,tb),b1=tri(current,pose1,p.outer,tb);
        const at=(v,w,t)=>v.map((x,i)=>mix(x,w[i],t));
        function interval(lo,hi,level){
          if(--budget.left<0)return 'garment_interaction_sweep_budget';
          intervals++;deepest=Math.max(deepest,level);
          const al=at(a0,a1,lo),ah=at(a0,a1,hi),bl=at(b0,b1,lo),bh=at(b0,b1,hi);
          // All projected positions lie in the convex hull of the endpoint
          // triangles. A separating axis on those hulls certifies no overlap.
          const A=[...al,...ah],B=[...bl,...bh],mid=(lo+hi)/2,am=at(a0,a1,mid),bm=at(b0,b1,mid);
          for(const axis of [{x:1,y:0},{x:0,y:1},...[am,bm].flatMap(t=>t.map((v,i)=>({x:t[(i+1)%3].y-v.y,y:v.x-t[(i+1)%3].x}))) ]){
            const len=Math.hypot(axis.x,axis.y);if(len<1e-10)continue;
            const project=v=>(axis.x*v.x+axis.y*v.y)/len,ap=A.map(project),bp=B.map(project);
            if(Math.max(...ap)<=Math.min(...bp)||Math.max(...bp)<=Math.min(...ap))return null;
          }
          // Every interpolated depth lies within the endpoint vertex ranges.
          if(ordered&&Math.min(...B.map(v=>v.z))-Math.max(...A.map(v=>v.z))>=required)return null;
          if(garmentCross(am[0],am[1],am[2])<=1e-8||garmentCross(bm[0],bm[1],bm[2])<=1e-8)return 'garment_interaction_sweep_unverified';
          if(garmentTriangleOverlap(am,bm)){
            const poly=garmentOverlapPolygon(am,bm);
            if(poly.length<3)return 'garment_interaction_sweep_unverified';
            if(!ordered||poly.some(v=>garmentDepthAt(bm,v)-garmentDepthAt(am,v)<required-1e-8))return 'garment_interaction_sweep_collision';
          }
          if(level>=policy.maxDepth)return 'garment_interaction_sweep_unverified';
          return interval(lo,mid,level+1)||interval(mid,hi,level+1);
        }
        const error=interval(0,1,0);
        if(error)return {ok:false,error,pair:{inner:p.inner,outer:p.outer},intervals,trianglePairs,deepest};
      }
    }
    return {ok:true,intervals,trianglePairs,deepest,model:'linear-endpoint-conservative'};
  }

  // Common grid of accepted adaptive solver snapshots; authored depth is
  // interpolated between outer frames. Each captured XY segment is checked.
  function garmentCapturedSweep(plan,sections,seams,previous,current,policy,budget){
    const start=plan.poses.find(p=>p.id===previous.poseId),end=plan.poses.find(p=>p.id===current.poseId);
    if(!start||!end)fail('garment_interaction_pose');
    for(const p of plan.pairs)if((start.drawOrder.indexOf(p.inner)<start.drawOrder.indexOf(p.outer))!==(end.drawOrder.indexOf(p.inner)<end.drawOrder.indexOf(p.outer)))
      return {ok:false,error:'garment_captured_depth_order_change',pair:{inner:p.inner,outer:p.outer}};
    const count=policy.substeps;
    for(const [k,q] of current.posed)if(q.substepTrace?.length!==count||q.substepTrace.some(v=>v.length!==sections.get(k).attachment.mesh.vertices.length))
      return {ok:false,error:'garment_captured_trace_missing'};
    let last=previous,intervals=0,trianglePairs=0,deepest=0,maxSeamGap=0;
    for(let i=0;i<count;i++){
      const u=(i+1)/count,posed=new Map(),offsets=new Map();
      for(const [k,q] of current.posed){
        posed.set(k,{vertices:q.substepTrace[i]});
        offsets.set(k,q.vertices.map((v,j)=>{
          const a=start.depths[k]+(previous.offsets?.get(k)[j]??0),b=end.depths[k]+(current.offsets?.get(k)[j]??0);
          return a+(b-a)*u-end.depths[k];
        }));
      }
      for(const [a,b] of seams){
        const v=posed.get(a.partId).vertices[a.vertex],w=posed.get(b.partId).vertices[b.vertex];
        const gap=Math.hypot(v.x-w.x,v.y-w.y);maxSeamGap=Math.max(maxSeamGap,gap);
        if(gap>1e-5)return {ok:false,error:'garment_captured_seam_gap',substep:i+1};
      }
      const state={poseId:current.poseId,posed,offsets};
      const endpoint=checkGarmentInteractions(plan,state.poseId,sections,posed,budget,offsets);
      if(!endpoint.ok)return {ok:false,error:'garment_captured_contact_collision',pair:endpoint.pair,substep:i+1,intervals};
      const q=garmentInteractionSweep(plan,sections,last,state,policy,budget);
      intervals+=q.intervals;trianglePairs+=q.trianglePairs;deepest=Math.max(deepest,q.deepest);
      if(!q.ok)return {...q,intervals,trianglePairs,substep:i+1};
      last=state;
    }
    return {ok:true,model:'captured-substeps-piecewise-linear',capturedSubsteps:count,intervals,trianglePairs,deepest,maxSeamGap};
  }
  function replayMultiGarmentAuthoringPipeline(input){
    if(!record(input)||!Number.isInteger(input.width)||!Number.isInteger(input.height)||
      input.width<1||input.height<1||input.width>2048||input.height>2048||
      !Array.isArray(input.frames)||!input.frames.length||input.frames.length>120||
      !Array.isArray(input.sections)||input.sections.length<2||input.sections.length>16||
      !Array.isArray(input.seams)||input.seams.length>256)fail('multi_garment_input');
    if(input.coupled!==undefined&&typeof input.coupled!=='boolean')fail('multi_garment_coupling_policy');
    const depth=prepareGarmentDepthDraft(input.depth),garmentParts=depth.parts.filter(p=>p.kind==='garment');
    if(garmentParts.length!==input.sections.length||input.width*input.height*input.frames.length*depth.parts.length>16777216)fail('multi_garment_budget_or_parts');
    const interaction=input.interactions===undefined?null:prepareGarmentInteractionDraft(input.depth,input.interactions);
    const sweep=input.interactionSweep??null;
    if(input.interactionSweep!==undefined&&(!interaction||!record(sweep)||!Number.isInteger(sweep.maxDepth)||sweep.maxDepth<0||sweep.maxDepth>12||(sweep.substeps!==undefined&&(!Number.isInteger(sweep.substeps)||sweep.substeps<1||sweep.substeps>32))))fail('garment_interaction_sweep_policy');
    const friction=input.friction===undefined?null:garmentFrictionPolicy(input.friction,interaction);
    const correction=input.depthCorrection??null;
    if(input.depthCorrection!==undefined&&(!interaction||!record(correction)||!Number.isFinite(correction.maxCorrection)||correction.maxCorrection<=0||correction.maxCorrection>10||
      !Number.isFinite(correction.maxFrameChange)||correction.maxFrameChange<=0||correction.maxFrameChange>10||
      !Number.isInteger(correction.iterations)||correction.iterations<1||correction.iterations>32))fail('garment_depth_correction_policy');
    const expected=new Map(garmentParts.map(p=>[p.id,p])),sections=new Map();
    let textureBytes=0,totalVertices=0;
    for(const s of input.sections){
      if(!record(s)||!expected.has(s.partId)||sections.has(s.partId)||!record(s.texture))fail('multi_garment_section');
      textureBytes+=s.texture.rgba?.byteLength??0;
      if(textureBytes>33554432)fail('multi_garment_texture_budget');
      const draft=prepareGarmentMeshDraft(s.texture),attachment=prepareGarmentAttachmentDraft(draft,s.anchors),collision=prepareGarmentCollisionDraft(s.collision);
      totalVertices+=draft.vertices.length;if(totalVertices>4096)fail('multi_garment_mesh_budget');
      const texture={width:s.texture.width,height:s.texture.height,rgba:new Uint8Array(s.texture.rgba)};
      const controller=createSkeletalGarmentController(attachment.mesh,s.material,attachment.boneIds,collision.regions);
      controller.begin(1);
      sections.set(s.partId,{draft,attachment,collision,texture,controller,material:copy(s.material),boundary:new Set(draft.boundaryEdges.flat())});
    }
    const used=new Set(),seams=input.seams.map(pair=>{
      if(!Array.isArray(pair)||pair.length!==2)fail('multi_garment_seam');
      const endpoints=pair.map(p=>{
        const s=record(p)?sections.get(p.partId):null;
        if(!s||!Number.isInteger(p.vertex)||!s.boundary.has(p.vertex))fail('multi_garment_seam');
        const k=p.partId+':'+p.vertex;if(used.has(k))fail('multi_garment_seam');used.add(k);
        return {partId:p.partId,vertex:p.vertex};
      });
      const [a,b]=endpoints;
      if(a.partId===b.partId||expected.get(a.partId).garmentId!==expected.get(b.partId).garmentId)fail('multi_garment_seam');
      const u=sections.get(a.partId).attachment.mesh.vertices[a.vertex],v=sections.get(b.partId).attachment.mesh.vertices[b.vertex];
      if(Math.hypot(u.x-v.x,u.y-v.y)>1e-8)fail('multi_garment_seam_rest_gap');
      return endpoints;
    });
    // Build one solver per seam-connected group, not per entire wardrobe.
    // Sections without seams retain independent material and removal semantics.
    const groups=[];
    if(input.coupled===true){
      const neighbors=new Map([...sections.keys()].map(k=>[k,new Set()]));
      for(const [a,b] of seams){neighbors.get(a.partId).add(b.partId);neighbors.get(b.partId).add(a.partId);}
      const visited=new Set();
      for(const k of sections.keys())if(!visited.has(k)){
        const members=[k];visited.add(k);
        for(let j=0;j<members.length;j++)for(const next of neighbors.get(members[j]))if(!visited.has(next)){visited.add(next);members.push(next);}
        if(members.length===1){groups.push({members,controller:sections.get(k).controller});continue;}
        const first=sections.get(k),mesh={vertices:[],triangles:[],seams:[],coupledSeams:true},offsets=new Map(),bones=new Set();
        const same=(a,b)=>canonicalGarmentBinding(a)===canonicalGarmentBinding(b);
        for(const partId of members){
          const s=sections.get(partId);
          if(!same(s.material,first.material)||!same({regions:s.collision.regions},{regions:first.collision.regions}))fail('multi_garment_coupled_material_or_regions');
          const offset=mesh.vertices.length;offsets.set(partId,offset);
          mesh.vertices.push(...s.attachment.mesh.vertices);mesh.triangles.push(...s.attachment.mesh.triangles.map(t=>t.map(i=>i+offset)));
          for(const bone of s.attachment.boneIds)bones.add(bone);
        }
        for(const [a,b] of seams)if(offsets.has(a.partId))mesh.seams.push([offsets.get(a.partId)+a.vertex,offsets.get(b.partId)+b.vertex]);
        if(mesh.vertices.length>512||mesh.triangles.length>1024)fail('multi_garment_coupled_mesh_budget');
        const controller=createSkeletalGarmentController(mesh,first.material,[...bones],first.collision.regions);controller.begin(1);
        groups.push({members,controller,offsets});
      }
    }else for(const [partId,s] of sections)groups.push({members:[partId],controller:s.controller});
    const frames=[],budget={left:33554432},interactionBudget={left:2097152};let previousCorrection=null,previousFriction=null,previousSweep=null;const sweepBudget={left:2097152};
    const report=(passed,failure=null)=>({schema:'zoe-multi-garment-authoring-replay-v1',space:depth.space,status:'authoring-only',productionReady:false,
      passed,failure,prepared:[...sections].map(([partId,s])=>({partId,vertices:s.draft.vertices.length,triangles:s.draft.triangles.length,regions:s.collision.regions.length})),
      seamCount:seams.length,coupled:input.coupled===true,solverGroups:groups.map(g=>[...g.members]),interactionPairCount:interaction?.pairs.length??0,frames});
    for(let i=0;i<input.frames.length;i++){
      const frame=input.frames[i];
      if(!record(frame)||!record(frame.snapshot)||!record(frame.clock)||!Array.isArray(frame.layers)||
        frame.layers.length!==depth.parts.length-sections.size||frame.layers.some(l=>!record(l)||sections.has(l.id))||
        !Array.isArray(frame.targets)||!frame.targets.length||
        frame.targets.some(t=>!record(t)||!Array.isArray(t.garmentIds)||!t.garmentIds.length||t.garmentIds.some(k=>!sections.has(k)))||
        (frame.masks!==undefined&&(!record(frame.masks)||Object.keys(frame.masks).some(k=>!sections.has(k)))))fail('multi_garment_frame');
      const posed=new Map(),appliedFriction=[],localApplied=[];
      for(const g of groups){
        const load=g.members.reduce((a,k)=>{const v=previousFriction?.loads.get(k);return {x:a.x+(v?.x??0),y:a.y+(v?.y??0)};},{x:0,y:0});
        load.x/=g.members.length;load.y/=g.members.length;
        const x=frame.clock.x,y=frame.clock.y;
        const valid=Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x)<=1&&Math.abs(y)<=1;
        // Preserve original input validation; do not clamp invalid host loads.
        const ax=friction&&valid?Math.max(-1,Math.min(1,x+load.x)):x,ay=friction&&valid?Math.max(-1,Math.min(1,y+load.y)):y;
        if(friction&&valid)appliedFriction.push({members:[...g.members],x:ax-x,y:ay-y});
        const vertexLoads=friction?.mode==='local'?g.members.flatMap(k=>previousFriction?.vertexLoads.get(k)??sections.get(k).attachment.mesh.vertices.map(()=>({x:0,y:0}))):undefined;
        if(vertexLoads)localApplied.push({members:[...g.members],loadedVertices:vertexLoads.filter(v=>Math.hypot(v.x,v.y)>1e-10).length,maxLoad:Math.max(0,...vertexLoads.map(v=>Math.hypot(v.x,v.y)))});
        const q=g.controller.update(frame.snapshot,{...frame.clock,x:ax,y:ay,vertexLoads,synchronizedSubsteps:sweep?.substeps,session:1});
        if(!q.ok)return report(false,{index:i,stage:'physics',partId:g.members[0],...(g.members.length>1?{group:[...g.members]}:{}),error:q.error});
        for(const partId of g.members){
          const offset=g.offsets?.get(partId)??0,count=sections.get(partId).draft.vertices.length;
          posed.set(partId,{...q,vertices:q.vertices.slice(offset,offset+count),...(q.substepTrace?{substepTrace:q.substepTrace.map(v=>v.slice(offset,offset+count))}:{})});
        }
      }
      let maxSeamGap=0;
      for(const [a,b] of seams){
        const u=posed.get(a.partId).vertices[a.vertex],v=posed.get(b.partId).vertices[b.vertex];
        const gap=Math.hypot(u.x-v.x,u.y-v.y);maxSeamGap=Math.max(maxSeamGap,gap);
        if(gap>1e-5)return report(false,{index:i,stage:'seam',error:'multi_garment_seam_gap',parts:[a.partId,b.partId],gap});
      }
      if(frame.vertexDepthOffsets!==undefined&&!interaction)fail('garment_interaction_vertex_depth');
      let offsets=frame.vertexDepthOffsets===undefined?null:garmentFrameDepthOffsets(frame.vertexDepthOffsets,sections),adjustment=null;
      if(correction){
        if(!offsets)fail('garment_depth_correction_offsets');
        adjustment=correctGarmentDepth(interaction,frame.poseId,sections,posed,seams,offsets,correction,interactionBudget,previousCorrection);
        if(!adjustment.ok)return report(false,{index:i,stage:'depth-correction',error:adjustment.error});
        offsets=adjustment.offsets;
      }
      const contact=interaction?checkGarmentInteractions(interaction,frame.poseId,sections,posed,interactionBudget,offsets):null;
      if(contact&&!contact.ok)return report(false,{index:i,stage:'interaction',error:contact.error,pair:contact.pair});
      const sweepState={poseId:frame.poseId,posed,offsets};
      const swept=sweep&&previousSweep?(sweep.substeps===undefined?garmentInteractionSweep(interaction,sections,previousSweep,sweepState,sweep,sweepBudget):garmentCapturedSweep(interaction,sections,seams,previousSweep,sweepState,sweep,sweepBudget)):null;
      if(swept&&!swept.ok)return report(false,{index:i,stage:'interaction-sweep',error:swept.error,pair:swept.pair,intervals:swept.intervals,...(swept.substep?{substep:swept.substep}:{})});
      const layers=[...frame.layers];
      for(const [partId,s] of sections){
        const alpha=rasterGarmentDraftAlpha(s.attachment.mesh,posed.get(partId).vertices,s.texture,input.width,input.height,budget);
        layers.push({id:partId,alpha,...(frame.masks&&Object.hasOwn(frame.masks,partId)?{mask:frame.masks[partId]}:{})});
      }
      const coverage=auditGarmentCoverage({width:input.width,height:input.height,depth:input.depth,poseId:frame.poseId,layers,
        targets:frame.targets,minCoverage:input.minCoverage,minBodyAlpha:input.minBodyAlpha});
      if(!coverage.passed)return report(false,{index:i,stage:'coverage',error:'garment_coverage_failed',targets:coverage.targets.map(({gapMask,...t})=>t)});
      if(sweep)previousSweep=sweepState;
      if(adjustment)previousCorrection=adjustment.delta;
      if(friction)previousFriction=friction.mode==='local'?garmentLocalFriction(friction,interaction,frame.poseId,sections,posed,offsets,frame.clock.time,previousFriction,interactionBudget):garmentFrictionFeedback(friction,contact,posed,frame.clock.time,previousFriction);
      frames.push({index:i,sequence:frame.snapshot.sequence,time:frame.clock.time,maxSeamGap,coveragePassed:true,...(contact?{interactions:contact.pairs}:{}),...(adjustment?{depthCorrection:adjustment.stats}:{}),...(swept?{interactionSweep:swept}:{}),...(friction?{friction:{pairs:previousFriction.pairs,applied:appliedFriction,...(friction.mode==='local'?{localApplied}: {})}}:{}),
        sections:[...posed].map(([partId,q])=>({partId,substeps:q.substeps,maxEdgeStrain:q.maxEdgeStrain})),
        targets:coverage.targets.map(({gapMask,...t})=>t)});
    }
    return report(true);
  }
  return Object.freeze({SLOTS, validateCatalog, createController, createGarmentMesh, createBoundGarmentMesh, createGarmentFrameController, createSkeletalGarmentController, createCalibratedGarmentController, canonicalGarmentBinding, loadCalibratedGarmentController, prepareGarmentMeshDraft, prepareGarmentAttachmentDraft, prepareGarmentCollisionDraft, prepareGarmentDepthDraft, auditGarmentCoverage, replayGarmentAuthoringPipeline, replayMultiGarmentAuthoringPipeline, prepareGarmentInteractionDraft});
});
