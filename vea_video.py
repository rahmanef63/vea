"""Bounded structural checks for a shot plan. No media access or rendering."""


def fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= obj.keys() <= set(required) | set(optional):
        raise ValueError('Invalid video plan fields')


def sequence(values, name, limit, minimum=0):
    if not isinstance(values, list) or not minimum <= len(values) <= limit:
        raise ValueError(f'Invalid {name} count')
    return values


def integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f'Invalid {name}')
    return value


def points(values, start, end, name, count=None):
    sequence(values, name, 4096 if count is None else count, count or 0)
    previous = start - 1
    for frame in values:
        previous = integer(frame, previous + 1, end - 1, name)
    return values


def intervals(values, frames, name):
    previous = 0
    for i, pair in enumerate(sequence(values, name, 4096), 1):
        start, end = sequence(pair, name, 2, 2)
        integer(start, previous, frames - 1, f'{name} start at cue {i}')
        previous = integer(end, start + 1, frames, f'{name} end at cue {i}')
    return len(values)


def rectangle(coords, bounds, name):
    left, top, right, bottom = sequence(coords, name, 4, 4)
    x0, y0, x1, y1 = bounds
    integer(left, x0, x1 - 1, name)
    integer(top, y0, y1 - 1, name)
    integer(right, left + 1, x1, name)
    integer(bottom, top + 1, y1, name)
    return coords


def layout(view, frames, aspect):
    fields(view, ['safe', 'boxes'])
    safe = rectangle(view['safe'], (0, 0, 1000, 1000), f'{aspect} safe area')
    # Only simultaneous, protected boxes collide. Touching edges are valid.
    boxes = sequence(view['boxes'], 'boxes', 512, 1)
    for i, box in enumerate(boxes, 1):
        start, end, *coords = sequence(box, 'box', 6, 6)
        name = f'{aspect} box {i}'
        integer(start, 0, frames - 1, name)
        integer(end, start + 1, frames, name)
        x0, y0, x1, y1 = rectangle(coords, safe, name)
        for j, (a, b, l, t, r, bottom) in enumerate(boxes[:i-1], 1):
            if start < b and a < end and x0 < r and l < x1 and y0 < bottom and t < y1:
                raise ValueError(f'{name} overlaps box {j} at frame {max(start, a)}')
    return len(boxes)


def check_plan(plan):
    fields(plan, ['fps', 'frames', 'pace', 'scenes', 'changes', 'layouts'],
           ['voice', 'captions', 'sfx'])
    fps = integer(plan['fps'], 1, 240, 'fps')
    frames = integer(plan['frames'], 1, fps * 86400, 'duration')
    if plan['pace'] not in ('standard', 'fast-demo'):
        raise ValueError('Invalid pacing profile')
    scenes = sequence(plan['scenes'], 'scenes', 512, 1)
    previous = 0
    for i, scene in enumerate(scenes, 1):
        fields(scene, ['start', 'end'], ['interaction'])
        integer(scene['start'], previous, previous, f'scene {i} start')
        end = integer(scene['end'], previous + 1, frames, f'scene {i} end')
        if 'interaction' in scene:
            points(scene['interaction'], previous, end, f'scene {i} interaction', 4)
        previous = end
    if previous != frames:
        raise ValueError('Scenes do not cover the timeline')
    # A cut alone need not change what the viewer sees.
    changes = points(plan['changes'], 1, frames, 'visual change')
    longest = max(b - a for a, b in zip([0, *changes], [*changes, frames]))
    if plan['pace'] == 'fast-demo' and longest > 3 * fps:
        raise ValueError('Fast demo has a planned hold longer than three seconds')
    layouts = plan['layouts']
    if not isinstance(layouts, dict) or not layouts or not layouts.keys() <= {'16:9', '9:16'}:
        raise ValueError('Invalid delivery layouts')
    return dict(scope='video-plan', frames=frames, fps=fps, scenes=len(scenes),
                longest_hold_frames=longest,
                boxes={aspect: layout(view, frames, aspect) for aspect, view in layouts.items()},
                voice=intervals(plan.get('voice', []), frames, 'voice'),
                captions=intervals(plan.get('captions', []), frames, 'captions'),
                sfx=len(points(plan.get('sfx', []), 0, frames, 'sfx')))
