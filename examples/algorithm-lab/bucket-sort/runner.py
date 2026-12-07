import json
import sys
from visualizer import EVENT_PREFIX, Card, Visualizer, capture_frame


def emit(event):
    print(EVENT_PREFIX + json.dumps(event), flush=True)


def result_error(viz, result):
    """Why the returned value is not the result of the student's bucket sort, or None if it is."""
    if len(viz.buckets) != viz.n:
        return f'You created {len(viz.buckets)} buckets, but n = {viz.n}. Create exactly n buckets.'
    returns_output = (isinstance(result, list) and all(type(c) is Card for c in result)
                      and [c.id for c in result] == [c.id for c in viz.output])
    if returns_output:
        return None
    if viz.output or not viz.cards:
        return 'Return the concatenated list, like line 9 of the pseudocode: return concatenate(B).'
    return 'Call concatenate(B) and return its result, like lines 8–9 of the pseudocode.'


def crash_event(exc):
    event = {'op': 'error', 'message': f'{type(exc).__name__}: {exc}'[:300]}
    if isinstance(exc, SyntaxError) and exc.lineno:
        event['line'] = exc.lineno
    traceback = exc.__traceback__
    while traceback:  # The innermost student frame is where the crash happened.
        if traceback.tb_frame.f_code.co_filename == 'student.py':
            try:
                event.update(capture_frame(traceback.tb_frame, traceback.tb_lineno))
            except Exception:
                event['line'] = traceback.tb_lineno
        traceback = traceback.tb_next
    return event


def main():
    payload = json.load(sys.stdin)
    n = payload['n']
    viz = Visualizer(payload['values'], emit, n)
    try:
        scope = viz.student_scope()
        exec(compile(payload['code'], 'student.py', 'exec'), scope)
        result = scope['bucket_sort'](viz.cards, n)
        error = result_error(viz, result)
        if error:
            emit({'op': 'error', 'message': error})
    except BaseException as exc:  # Student code may raise anything, even SystemExit; report it instead of dying.
        emit(crash_event(exc))


main()
