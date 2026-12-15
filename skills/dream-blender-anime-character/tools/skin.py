"""Inspect source control vertices. Only edit explicitly selected single-user meshes."""
import math


def inspect(obj, rig, limit, normalize=False):
    mods = [m for m in obj.modifiers if m.type == 'ARMATURE']
    problems = []
    if len(mods) != 1 or mods[0].object != rig:
        problems.append('expected a single matching armature modifier')
    elif not mods[0].show_viewport or not mods[0].use_vertex_groups:
        problems.append('disabled modifier or vertex groups')
    elif mods[0].vertex_group or mods[0].use_bone_envelopes:
        problems.append('masked or envelope deformation')
    if obj.parent_type == 'BONE':
        problems.append('bone parenting')
    if not obj.data.vertices:
        problems.append('empty mesh')
    groups = {g.index: g for g in obj.vertex_groups
              if (bone := rig.data.bones.get(g.name)) and bone.use_deform}
    if normalize and (problems or obj.data.users != 1 or obj.library or obj.data.library):
        raise ValueError('unsafe to normalize '+obj.name+' '+str(problems))
    counts = dict(unassigned=0, non_unit=0, over_limit=0, invalid=0, locked_conflict=0)
    samples = {k: [] for k in counts}
    peak = changed = 0

    def mark(key):
        counts[key] += 1
        if len(samples[key]) < 12:
            samples[key].append(v.index)

    for v in obj.data.vertices:
        entries = [(groups[g.group], g.weight) for g in v.groups if g.group in groups]
        if any(not math.isfinite(w) or not 0 <= w <= 1 for _, w in entries):
            mark('invalid')
            continue
        entries = [(group, w) for group, w in entries if w > 0]
        if not entries:
            mark('unassigned')
            continue
        n = len(entries)
        peak = max(peak, n)
        total = sum(w for _, w in entries)
        if n > limit:
            mark('over_limit')
        if abs(total-1) > 1e-5:
            mark('non_unit')
        if n <= limit and abs(total-1) <= 1e-7:
            continue
        fixed = [w for group, w in entries if group.lock_weight]
        budget = 1-sum(fixed)
        free = sorted(((g, w) for g, w in entries if not g.lock_weight),
                      key=lambda item: (-item[1], item[0].index))
        slots = limit-len(fixed)
        if slots < 0 or budget < -1e-7 or (budget > 1e-7 and (not free or slots == 0)):
            mark('locked_conflict')
            continue
        if normalize:
            denom = sum(w for _, w in free[:slots])
            for i, (group, w) in enumerate(free):
                if i >= slots or budget <= 1e-7:
                    group.remove([v.index])
                else:
                    group.add([v.index], w*budget/denom, 'REPLACE')
            changed += 1
    return dict(vertices=len(obj.data.vertices), peak=peak, problems=problems, **counts,
                sample_indices=samples, changed=changed,
                locked=[g.name for g in groups.values() if g.lock_weight],
                excluded_groups=[g.name for g in obj.vertex_groups if g.index not in groups])


def issues(results):
    return [name for name, item in results.items()
            if item['problems'] or any(item[k] for k in ('unassigned', 'over_limit', 'non_unit', 'invalid'))]
