"""Pose-space targets for index-preserving armature meshes. Run in a working copy."""
import bpy
import numpy as np


def positions(obj):
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    buf = np.empty(len(ev.data.vertices)*3, 'f')
    ev.data.vertices.foreach_get('co', buf)
    world = np.array(ev.matrix_world)
    return buf.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]


def solve_pose(obj, ids, targets, *, limit, tolerance):
    """Return local offsets. Targets are absolute world coordinates, in scene units.

    Only linear, pointwise modifiers are supported. Caller freezes animation and
    pose, resolves masks explicitly and publishes the returned deltas separately.
    """
    if obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.users != 1:
        raise ValueError('work on a single-user mesh in object mode')
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative or obj.show_only_shape_key:
        raise ValueError('create a relative Basis first and disable pinning')
    for m in obj.modifiers:
        if m.show_viewport and m.type != 'ARMATURE':
            raise ValueError('resolve non-armature modifier first: '+m.name)
    ids = np.asarray(ids)
    targets = np.asarray(targets, dtype=float)
    if (ids.ndim != 1 or ids.dtype.kind not in 'iu' or not ids.size or
            len(np.unique(ids)) != len(ids) or ids.min() < 0 or ids.max() >= len(obj.data.vertices)):
        raise ValueError('expected unique in-range vertex ids')
    if targets.shape != (len(ids), 3) or not np.isfinite(targets).all():
        raise ValueError('expected finite 3D targets')
    if not np.isfinite([limit, tolerance]).all() or min(limit, tolerance) <= 0:
        raise ValueError('expected positive movement and residual limits')
    base = positions(obj)
    if len(base) != len(obj.data.vertices):
        raise ValueError('topology changed')
    ref = keys.reference_key
    buf = np.empty(len(ref.data)*3, dtype='f')
    ref.data.foreach_get('co', buf)
    bind = buf.reshape(-1, 3).astype(float)
    step = max(float(np.ptp(bind, axis=0).max())*.005, 1e-5)
    index = obj.active_shape_key_index
    probe = obj.shape_key_add(name='PoseProbe', from_mix=False)
    try:
        probe.relative_key = ref
        probe.value = 1.0
        def sample(delta):
            v = bind.copy()
            v[ids] += delta
            probe.data.foreach_set('co', v.astype('f').ravel())
            keys.update_tag()
            obj.data.update()
            return positions(obj)[ids]
        jac = np.stack([(sample(axis*step)-base[ids])/step for axis in np.eye(3)], axis=-1)
        if not np.isfinite(jac).all() or np.linalg.cond(jac).max() > 80:
            raise ValueError('ill-conditioned pose, check bone transforms')
        offset = np.linalg.solve(jac, (targets-base[ids])[..., None])[..., 0]
        if not np.isfinite(offset).all() or np.linalg.norm(offset, axis=1).max() > limit:
            raise ValueError('local movement exceeds limit')
        residual = float(np.max(np.linalg.norm(sample(offset)-targets, axis=1)))
        if not np.isfinite(residual) or residual > tolerance:
            raise ValueError('residual exceeds tolerance: '+str(residual))
        return offset, residual
    finally:
        obj.shape_key_remove(probe)
        obj.active_shape_key_index = index
        obj.data.update()
        bpy.context.view_layer.update()


def compare_fixed(before, after, ids, tolerance):
    """Check locked world-space landmarks from the same camera and pose."""
    a, b = np.asarray(before, float), np.asarray(after, float)
    i = np.asarray(ids)
    if (a.shape != b.shape or a.ndim != 2 or a.shape[1] != 3 or not i.size or
            i.dtype.kind not in 'iu' or i.ndim != 1 or i.min() < 0 or i.max() >= len(a)
            or tolerance < 0 or not np.isfinite(tolerance)):
        raise ValueError('check correspondence and fixed selection')
    d = np.linalg.norm(b[i]-a[i], axis=1)
    if not np.isfinite(d).all():
        raise ValueError('non-finite coordinate')
    return dict(count=len(i), worst=int(i[d.argmax()]), maximum=float(d.max()),
                outside=int(np.sum(d > tolerance)), passed=bool(d.max() <= tolerance))
