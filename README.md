# ingi-task-dev

Local INGInious matching the ansible deployment, minus Traefik/TLS/oauth2-proxy/LDAP.
Plain http on `:8080`.

```sh
docker compose up -d          # first run builds the frontend image (~10 min)
```

Log in at http://localhost:8080 as `superadmin` / `superadmin` (seeded on every
frontend start, `ADMIN_USER`/`ADMIN_PASSWORD` in `.env`; changing the username
means changing `superadmins:` in `configuration.yaml` too).

Courses live in `TASKS_DIR` (`./data/tasks`). Point it at a taskset checkout:

```sh
TASKS_DIR=~/Dev/INGI-FIX/taskset-test/tasks docker compose up -d
```

or use a `.env` file, as shown below. The frontend and both agents will see the same tasks.

## .env

`docker compose` reads `.env` from this directory automatically; `env.example` is
a template you can use (`cp env.example .env`). Edit it in place, or override per
invocation (`HTTP_PORT=9000 docker compose up -d`).

| Variable | Default | Effect |
| --- | --- | --- |
| `INGI_REPO` | `https://github.com/INGInious/INGInious` | Cloned in the image build |
| `INGI_REF` | `37f4438…` | Commit to check out |
| `HTTP_PORT` | `8080` | Host port mapped to the frontend's 8000 |
| `TASKS_DIR` | `./data/tasks` | Bind-mounted at `/inginious/tasks` in the frontend and both agents |
| `ADMIN_USER`/`ADMIN_PASSWORD` | `superadmin` | Seeded into Mongo on every frontend start |

## Rebuild after changing INGI_REF or plugins

```sh
docker compose up -d --build
```

## Scoreboard

`plugs/ntnu_inginious/ntnu_inginious/scoreboard.py` is enabled instead of
`inginious.frontend.plugins.scoreboard`, since it registers the same pages. It
reuses the INGInious scoreboard and, below it, shows logged in users a table
with their own private attempts (`custom.private_score`, from
`highscore = "private"` in the tdt4120-inginious graders).

## Interactive algorithm lab

The demo is tracked in `examples/algorithm-lab` and mounted read-only into the
frontend and both agents, independently of `TASKS_DIR`. Start/rebuild with
`docker compose up -d --build`, then log in and open:

<http://localhost:8080/course/algorithm-lab/bucket-sort>

Complete the Python TODOs and press the play button (with no recording to play, it runs
the code first). Each run is a normal,
graded INGInious submission. Previous, Next, Play, and the timeline
controls replay its public-example operations. Editing the code stops playback
and clears the old trace; run again to visualize the edited version. Saved traces
are matched against the editor source before playback (older recordings without
a source marker need to be rerun). The provided `insertion_sort`
helper records comparisons and swaps. Duplicate values retain distinct card IDs.
The starter intentionally puts every card in bucket zero; the board displays
that mistake so students can inspect it.

`algviz` extends the existing code problem type. Its grader runs student Python
through `run_student` with CPU, wall-time, and memory limits; a trusted replay
checks placement (each number must go into `B[⌊n · A[i]⌋]` with the number divided by 10),
preservation of cards, internal order, and concatenation order on seven inputs, using
different numbers of buckets `n`. Only the public trace is returned. Runtime errors retain
operations emitted before the error. Playback steps are API operations, not
individual Python statements. Like ordinary output-based graders, this checks
observable behavior rather than proving how arbitrary Python was implemented.

Docker builds a dedicated `algorithm-lab` grading image pinned by digest to agent
protocol 3, matching this server. The upstream floating `python3:latest` image
currently uses protocol 4 and is not used by this demo.

The demo course is read-only in the task editor; edit its tracked YAML files.
When deploying elsewhere, install the updated problem-types plugin and copy the
example course into that deployment's task directory.

Run the operation/grading regression tests with:

```sh
python3 -m unittest discover -s tests -v
```

The browser regression in `tests/algviz_playback.cjs` checks editing during
playback, rerunning without inner sorting, and saved playback. It requires
Playwright with Chromium and the running Docker stack; configure `ALGVIZ_URL`,
`ALGVIZ_USERNAME`, and `ALGVIZ_PASSWORD` to override the local demo defaults.

The course pseudocode is shown above the editor and the lines matching the current step
(1-3 create, 4-5 insert, 6-7 sort, 8-9 concatenate) are highlighted during playback.

Variable values appear at the right of the code lines (like inline values in a
debugger) for the function running at the current step, and a crash is kept as a
final step showing its line and variables. The runner records them next to each
operation; only plain values, cards, buckets and short lists are shown, and student
objects are never printed, so no student code runs while recording. Values are
captured when an operation happens, so a line such as `index = ...` shows its value
on the following operation line.

The student API provides `create_bucket`, `insert`, `insertion_sort`, `concatenate(buckets)`,
`compare`, and `swap` directly to `bucket_sort(A, n)`, which mirrors the course's
BUCKET-SORT(A, n) pseudocode: `A` is a list of plain numbers (integers that also remember which card they are, so equal
numbers stay distinguishable), `n` is the number of buckets and
`concatenate(B)` returns the output (line 9). Buckets support
`len(bucket)` and `bucket[i]`; use `swap` for recorded mutations. The optional
commented `def insertion_sort(bucket)` in the starter replaces the provided
algorithm when implemented. Existing code using the old `viz` argument must
be migrated to the new signature and function names (`move` is now `insert`, `collect`
is now `concatenate`, to match the textbook pseudocode).
