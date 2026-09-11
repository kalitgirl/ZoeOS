import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
rig_status = ROOT / "zoeos_ui/web/rig-status.js"
rig_css = (ROOT / "zoeos_ui/web/rig.css").read_text(encoding="utf-8")
policy = json.loads((ROOT / "AVATAR_LOCOMOTION_POLICY.json").read_text(encoding="utf-8"))
manifest = json.loads((ROOT / "AVATAR_LOCOMOTION_MANIFEST.json").read_text(encoding="utf-8"))

node_test = f"""
const fs = require('fs');
const vm = require('vm');
const source = fs.readFileSync({json.dumps(str(rig_status))}, 'utf8');
let mutationCallback = () => {{}};
const listeners = {{}};
const classes = new Set(['avatar', 'rig-ready']);
const classList = {{
  contains: (name) => classes.has(name),
  add: (name) => {{
    const changed = !classes.has(name);
    classes.add(name);
    if (changed) mutationCallback([{{ attributeName: 'class' }}]);
  }},
  remove: (name) => {{
    const changed = classes.delete(name);
    if (changed) mutationCallback([{{ attributeName: 'class' }}]);
  }},
}};
const avatar = {{
  dataset: {{ rig: 'mesh' }},
  classList,
  addEventListener: (name, fn) => {{ listeners[name] = fn; }},
}};
const label = {{ textContent: '' }};
const document = {{
  getElementById: (id) => id === 'zoeAvatar' ? avatar : (id === 'rigState' ? label : null),
}};
class MutationObserver {{
  constructor(callback) {{ mutationCallback = callback; }}
  observe() {{}}
}}
let frameQueue = [];
const requestAnimationFrame = (callback) => {{ frameQueue.push(callback); return frameQueue.length; }};
function flushFrames(limit = 12) {{
  let passes = 0;
  while (frameQueue.length) {{
    if (++passes > limit) throw new Error('animation_frame_loop');
    const queued = frameQueue;
    frameQueue = [];
    queued.forEach((callback) => callback());
  }}
}}
const window = {{}};
vm.runInNewContext(source, {{ document, MutationObserver, requestAnimationFrame, window, Object, Set, console }});
function emit(type, propertyName) {{
  if (!listeners[type]) throw new Error(`missing_listener:${{type}}`);
  listeners[type]({{ target: avatar, propertyName }});
}}
function assert(condition, message) {{ if (!condition) throw new Error(message); }}

assert(avatar.dataset.locomotion === 'idle', 'initial_locomotion_not_idle');

emit('transitionrun', 'left');
assert(avatar.dataset.locomotion === 'moving', 'transition_run_not_moving');
assert(classList.contains('walking'), 'transition_run_missing_walking');

classList.remove('walking');
assert(classList.contains('walking'), 'stale_timer_was_allowed_to_end_active_walk');

emit('transitioncancel', 'left');
emit('transitionrun', 'left');
flushFrames();
assert(avatar.dataset.locomotion === 'moving', 'retarget_cancel_ended_new_walk');
assert(classList.contains('walking'), 'retarget_cancel_removed_new_walking_class');

emit('transitionend', 'left');
flushFrames();
assert(avatar.dataset.locomotion === 'idle', 'terminal_transition_not_idle');
assert(!classList.contains('walking'), 'terminal_transition_left_walking_class');

classList.add('walking');
flushFrames();
assert(!classList.contains('walking'), 'noop_walk_left_phantom_gait');

emit('transitionrun', 'left');
emit('transitionrun', 'top');
emit('transitionend', 'left');
flushFrames();
assert(avatar.dataset.locomotion === 'moving', 'one_axis_end_stopped_other_axis');
assert(classList.contains('walking'), 'one_axis_end_removed_walking');
emit('transitionend', 'top');
flushFrames();
assert(avatar.dataset.locomotion === 'idle', 'multi_axis_terminal_not_idle');
assert(window.ZoeLocomotionState.isMoving() === false, 'diagnostic_state_not_idle');

console.log(JSON.stringify({{
  transition_guard_tracks_real_anchor_motion: true,
  stale_timer_cannot_end_newer_walk: true,
  retarget_cancel_preserves_new_transition: true,
  terminal_transition_clears_walk: true,
  noop_walk_clears_phantom_gait: true,
  multi_property_transition_waits_for_all_axes: true,
}}));
"""

with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as handle:
    handle.write(node_test)
    node_path = Path(handle.name)
try:
    completed = subprocess.run(
        ["node", str(node_path)],
        check=True,
        capture_output=True,
        text=True,
    )
finally:
    node_path.unlink(missing_ok=True)

behavior = json.loads(completed.stdout.strip())
assert all(behavior.values())

assert policy["schema"] == "zoeos.avatar-locomotion-policy.v1"
assert policy["runtime_evidence"]["watch_properties"] == ["left", "top"]
assert policy["authority"]["may_execute_commands"] is False
assert manifest["implementation"]["state_guard"] == "zoeos_ui/web/rig-status.js"
assert len(manifest["required_validation"]) == 7

# Preserve the v0.30.6 single-motion-owner correction while adding transition ownership.
walking_block = rig_css.split(".avatar.rig-ready.walking", 1)[1].split("}", 1)[0]
assert "animation: none" in walking_block

print(json.dumps({
    "v0306_transition_guard_tracks_real_anchor_motion": "pass",
    "v0306_stale_timer_cannot_end_newer_walk": "pass",
    "v0306_retarget_cancel_preserves_new_transition": "pass",
    "v0306_terminal_transition_clears_walk": "pass",
    "v0306_noop_walk_clears_phantom_gait": "pass",
    "v0306_multi_property_transition_waits_for_all_axes": "pass",
    "v0306_locomotion_guard_preserves_single_motion_owner": "pass"
}, indent=2))
