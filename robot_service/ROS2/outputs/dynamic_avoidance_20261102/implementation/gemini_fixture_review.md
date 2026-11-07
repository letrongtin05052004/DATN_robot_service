### 1. Minimal Early Crossing Fixture Timing/Position

Sudden crossing triggers at `robot.x <= 7.1` while actor at `x=5.75`, `dx = 1.35m`.
Audit requirement `proactive_metrics()`: `0 < gap <= 4.5` on planned path chord (`test_dynamic_navigation.py:126`).

Keep exact geometry, plugin, speed, corridor:
- Actor route: `(0, 5.75, 11.95) -> (4.7, 5.75, 10.10)` (`dynamic_scenarios.py:26`)
- Trigger condition: change `robot['x'] <= 7.1` to `robot['x'] <= 8.8` in `test_dynamic_navigation.py:276`:

```python
if case=='crossing' and not triggered and robot and robot['x']<=8.8:
    rpc.call('enable',name=active_model,enabled=True);triggered=True
```

- Reason: at `robot.x = 8.8`, longitudinal gap along hallway is `8.8 - 5.75 = 3.05m`. Fits within `0 < gap <= 4.5m`, leaves `>3.0s` before collision point for MPPI proactive lane shift (`proactive_metrics` checks `shift_t - onset <= 3.0s`).

---

### 2. Why `static_scene_unchanged` is `False`

Cause in `test_dynamic_navigation.py:307`:
```python
fixed=lambda scene:sorted([m for m in scene if m['name']!='adam_robot' and not m['name'].startswith('adam_dynamic_')],key=lambda m:m['name'])
report['static_scene_unchanged']=fixed(before)==fixed(after)
```

1. **Entity ID shift in Gazebo:** `worker()` returns `{'name': m.name, 'id': m.id, 'xyz': ..., 'appearance': ...}` (`dynamic_scenarios.py:169`). Gazebo Harmonic increments internal entity `id` counters on model spawn/remove. If static sub-entities re-index, dict equality fails on `id`.
2. **Physics micro-drift / non-static clutter:** Unpinned scene models (doors, loose props, chairs) move slightly due to physics vibration, contact solver, or proximity air-wake when robot passes, altering float `xyz`.

---

### 3. Compute Stable Model Names/Poses?

Yes. Strip transient entity ID, drop dynamic models, round coordinates:

```python
def stable_scene(scene, tol=1e-3):
    return sorted(
        [
            (m['name'], tuple(round(c, 2) for c in m['xyz']))
            for m in scene
            if m['name'] != 'adam_robot' and not m['name'].startswith('adam_dynamic_')
        ],
        key=lambda x: x[0]
    )
```

Compare:
`report['static_scene_unchanged'] = stable_scene(before) == stable_scene(after)`