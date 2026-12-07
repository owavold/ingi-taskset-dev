"""Operations a student's bucket sort may call, the events they record, and the replay that grades those events."""
import dis
import sys

MAX_BUCKETS = 10
MAX_OPERATIONS = 400
VALUE_SCALE = 10  # A[i] / 10 lies in [0, 1) like the textbook pseudocode
EVENT_PREFIX = 'ALGVIZ:'  # Marks event lines in the runner's stdout

MAX_STRING_CHARS = 12
MAX_LIST_ITEMS = 8
MAX_BUCKET_ITEMS = 10
MAX_VARIABLES_SHOWN = 10
MAX_VALUE_CHARS = 40


class Card(int):
    """A number of A that also remembers which input card it is, so equal numbers stay distinguishable."""
    def __new__(cls, id, value):
        card = super().__new__(cls, value)
        card.id = id
        return card

    def __repr__(self):
        return str(int(self))


class Bucket:
    """Readable card sequence; mutations go through the recorded operations."""
    def __init__(self, index):
        self.index = index
        self.cards = []

    def __len__(self):
        return len(self.cards)

    def __getitem__(self, position):
        return self.cards[position]


def format_value(value, depth=0):
    """Compact, side-effect-free text for a student variable (never calls student code)."""
    kind = type(value)
    if value is None or kind in (bool, int, float):
        return str(value)
    if kind is str:
        return repr(value[:MAX_STRING_CHARS])
    if kind is Card:
        return str(int(value))
    if kind is Bucket:
        shown = ', '.join(str(int(card)) for card in value.cards[:MAX_BUCKET_ITEMS])
        return '[' + shown + (', …' if len(value) > MAX_BUCKET_ITEMS else '') + ']'
    if kind in (list, tuple):
        if len(value) > MAX_LIST_ITEMS or depth:
            return f'{len(value)} items'
        return '[' + ', '.join(format_value(item, depth + 1) for item in value) + ']'
    return kind.__name__


def truncate(text, limit=MAX_VALUE_CHARS):
    return text if len(text) <= limit else text[:limit - 1] + '…'


def capture_frame(frame, line=None):
    """Where the student's code is, which lines belong to this function, and its variables."""
    code = frame.f_code
    info = {'line': line or frame.f_lineno}
    if code.co_name != '<module>':
        lines = [number for _, number in dis.findlinestarts(code) if number] or [code.co_firstlineno]
        info['scope'] = [code.co_firstlineno, max(lines)]
        variables = list(frame.f_locals.items())[:MAX_VARIABLES_SHOWN]
        info['vars'] = {name: truncate(format_value(value)) for name, value in variables
                        if not name.startswith(('_', '.'))}
    return info


class Visualizer:
    def __init__(self, values, emit, n):
        self.n = n
        self.cards = tuple(Card(i, v) for i, v in enumerate(values))
        self.buckets = []
        self.remaining = list(self.cards)
        self.output = []
        self.emit = emit
        self.steps = 0
        self.record_event('start', values=values, n=n)

    def record_event(self, op, **data):
        self.steps += 1
        if self.steps > MAX_OPERATIONS:
            raise ValueError(f'Operation limit reached ({MAX_OPERATIONS}). Check your loops.')
        frame = sys._getframe(1)
        while frame and frame.f_code.co_filename != 'student.py':
            frame = frame.f_back
        if frame:
            try:
                data.update(capture_frame(frame))
            except Exception:  # Inspecting student variables must never break the recording
                data['line'] = frame.f_lineno
        self.emit(dict(op=op, **data))

    def create_bucket(self, label=None):
        if len(self.buckets) >= MAX_BUCKETS:
            raise ValueError(f'At most {MAX_BUCKETS} buckets can be created.')
        index = len(self.buckets)
        self.record_event('create', bucket=index, label=str(f'B[{index}]' if label is None else label)[:MAX_VALUE_CHARS])
        bucket = Bucket(index)
        self.buckets.append(bucket)
        return bucket

    def is_input_card(self, card):
        # Identity, not equality: two cards with the same number are different cards.
        return isinstance(card, Card) and 0 <= card.id < len(self.cards) and self.cards[card.id] is card

    def cards_of(self, bucket):
        if not isinstance(bucket, Bucket) or not any(bucket is b for b in self.buckets):
            raise ValueError('Use a bucket returned by create_bucket in this run.')
        return bucket.cards

    # The event names 'move' and 'collect' are the stored trace format that algviz.js plays back.
    def insert(self, card, bucket):
        target = self.cards_of(bucket)
        if not self.is_input_card(card):
            raise ValueError('insert expects an element of A, for example insert(A[i], B[index]).')
        position = next((k for k, c in enumerate(self.remaining) if c is card), None)
        if position is None:
            raise ValueError('Each input card can be inserted exactly once.')
        self.record_event('move', card=card.id, bucket=bucket.index)
        del self.remaining[position]
        target.append(card)

    def compare(self, a, b):
        if not (self.is_input_card(a) and self.is_input_card(b)):
            raise ValueError('compare expects two elements of A or of a bucket.')
        self.record_event('compare', cards=[a.id, b.id])
        return (int(a) > int(b)) - (int(a) < int(b))

    def swap(self, bucket, i, j):
        target = self.cards_of(bucket)
        if any(type(k) is not int or not 0 <= k < len(target) for k in (i, j)):
            raise ValueError('Swap positions must be inside the bucket.')
        self.record_event('swap', bucket=bucket.index, i=i, j=j)
        target[i], target[j] = target[j], target[i]

    def insertion_sort(self, bucket):
        target = self.cards_of(bucket)
        for i in range(1, len(target)):
            j = i
            while j and self.compare(target[j - 1], target[j]) > 0:
                self.swap(bucket, j - 1, j)
                j -= 1

    def concatenate(self, buckets):
        """Append the cards of the given buckets to the output, one recorded step per bucket, in the order given."""
        if isinstance(buckets, Bucket):
            buckets = [buckets]
        try:
            buckets = list(buckets)
        except TypeError:
            raise ValueError('concatenate expects the list of buckets.') from None
        for bucket in buckets:
            self.concatenate_bucket(bucket)
        return list(self.output)

    def concatenate_bucket(self, bucket):
        target = self.cards_of(bucket)
        self.record_event('collect', bucket=bucket.index)
        self.output.extend(target)
        target.clear()

    def student_scope(self):
        return {name: getattr(self, name) for name in
                ('create_bucket', 'insert', 'insertion_sort', 'concatenate', 'compare', 'swap')}


def expected_buckets(value, n):
    """Bucket numbers accepted for floor(n * A[i]) with A[i] = value / 10 (exact, or the float formula)."""
    return {n * value // VALUE_SCALE, int(n * (value / VALUE_SCALE))}


def is_index(value, upper_bound):
    return type(value) is int and 0 <= value < upper_bound


class TraceValidator:
    """Replays untrusted student events on a fresh Visualizer and checks the bucket-sort rules."""
    def __init__(self, values, n):
        self.values = values
        self.n = n
        self.viz = Visualizer(values, lambda event: None, n)
        self.concatenated = []
        self.handlers = {'create': self.create, 'move': self.move, 'compare': self.compare,
                         'swap': self.swap, 'collect': self.collect}

    def replay(self, events):
        if len(events) > MAX_OPERATIONS:
            raise ValueError('Too many operations.')
        for event in events:
            if event['op'] == 'start':
                continue
            handler = self.handlers.get(event['op'])
            if handler is None:
                raise ValueError('Unknown operation.')
            handler(event)

    def check_result(self):
        if len(self.viz.buckets) != self.n or self.concatenated != list(range(self.n)):
            raise ValueError(f'Create n = {self.n} buckets and concatenate every bucket in order.')
        output = self.viz.output
        if [int(c) for c in output] != sorted(self.values) or len({c.id for c in output}) != len(self.values):
            raise ValueError('Output must contain every input card once, in ascending order.')

    def bucket_at(self, index):
        if not is_index(index, len(self.viz.buckets)):
            raise ValueError('Invalid bucket identity.')
        return self.viz.buckets[index]

    def card_at(self, card_id):
        if not is_index(card_id, len(self.values)):
            raise ValueError('Invalid card identity.')
        return self.viz.cards[card_id]

    def create(self, event):
        if len(self.viz.buckets) >= self.n:
            raise ValueError(f'Create exactly n = {self.n} buckets.')
        self.viz.create_bucket(event['label'])

    def move(self, event):
        card = self.card_at(event['card'])
        if self.concatenated:
            raise ValueError('Insert every card into a bucket before concatenating buckets.')
        if event['bucket'] not in expected_buckets(int(card), self.n):
            scaled = int(card) / VALUE_SCALE
            raise ValueError(
                f'{int(card)} / {VALUE_SCALE} = {scaled:g}, so it belongs in B[⌊n · A[i]⌋] = B[⌊{self.n} · {scaled:g}⌋] '
                f'= B[{self.n * int(card) // VALUE_SCALE}], but it was inserted into B[{event["bucket"]}].')
        self.viz.insert(card, self.bucket_at(event['bucket']))

    def compare(self, event):
        ids = event['cards']
        if len(ids) != 2:
            raise ValueError('Invalid comparison.')
        self.viz.compare(*(self.card_at(card_id) for card_id in ids))

    def swap(self, event):
        self.viz.swap(self.bucket_at(event['bucket']), event['i'], event['j'])

    def collect(self, event):
        index = event['bucket']
        if index != len(self.concatenated) or self.viz.remaining:
            raise ValueError('Insert all cards, then concatenate the buckets in order, starting with the first.')
        bucket = self.bucket_at(index)
        numbers = [int(card) for card in bucket.cards]
        if numbers != sorted(numbers):
            raise ValueError('Sort each bucket before concatenating it.')
        self.concatenated.append(index)
        self.viz.concatenate_bucket(bucket)


def validate(values, events, n):
    validator = TraceValidator(values, n)
    validator.replay(events)
    validator.check_result()
    return True
