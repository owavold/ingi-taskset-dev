/* Plays back the operation trace that the grader recorded for a submission. */
(function () {
    const PLAY_DELAY = 600, SLIDE_MS = 420;
    const MAX_TRACE_EVENTS = 402, MAX_CARDS = 100, DEFAULT_BUCKET_COUNT = 3;
    const STALE_CODE_MESSAGE = 'Code changed. Press play to run it again.';
    const DEBUG_STORAGE_KEY = 'algviz.debug';
    // Which lines of the course pseudocode each recorded step belongs to.
    const PSEUDO_LINES = {
        buckets: {create: [1, 2, 3], move: [4, 5], compare: [6, 7], swap: [6, 7], collect: [8, 9]},
    };
    const SUITS = [{symbol:'♠',name:'spades'},{symbol:'♥',name:'hearts',red:true},{symbol:'♣',name:'clubs'},{symbol:'♦',name:'diamonds',red:true}];
    const players = new Map();
    const exampleCards = [8,3,1,7,4,9,2,6,3,5,1,8];
    const element = (tag, cls, text) => {
        const node = document.createElement(tag); node.className = cls;
        if (text !== undefined) node.textContent = text;
        return node;
    };
    const storage = {
        read(key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
        write(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* storage unavailable: setting is not remembered */ } },
    };
    const cardName = value => value === 1 ? 'A' : String(value);

    function drawCards(container, ids, values, active) {
        container.replaceChildren();
        for (const id of ids) {
            const suit = SUITS[id % SUITS.length], rank = cardName(values[id]);
            const card = element('span', 'av-card' + (suit.red ? ' av-red' : '') + (active.includes(id) ? ' av-active' : ''));
            card.dataset.id = id; card.dataset.value = values[id];
            card.title = 'Card #' + (id + 1) + ', ' + (values[id] === 1 ? 'ace' : values[id]) + ' of ' + suit.name;
            // Real playing-card layout: corner index top-left and, rotated 180°, bottom-right.
            const corner = flip => { const c = element('b', 'av-corner' + (flip ? ' av-flip' : '')); c.append(element('span', '', rank), element('span', '', suit.symbol)); return c; };
            card.append(corner(false), element('i', '', suit.symbol), corner(true), element('small', '', '#' + (id+1)));
            container.append(card);
        }
    }

    // Applies the first `position` events to an empty board; pure, so it can be replayed from any step.
    function replay(events, position, values) {
        const board = {
            input: values.map((v, i) => i), output: [], buckets: [], active: [],
            explanation: events.length ? 'Ready. Press Next or Play to follow your code.' : 'Your operation trace will appear here.',
        };
        for (const e of events.slice(0, position)) {
            board.active = [];
            if (e.op === 'error') board.explanation = 'Your code stopped here: ' + e.message;
            if (e.op === 'start') board.explanation = 'Start with ' + values.length + ' unsorted cards.';
            if (e.op === 'create') { board.buckets.push({label:e.label,cards:[]}); board.explanation = 'Create bucket ' + e.label + '.'; }
            if (e.op === 'move') {
                if (!board.buckets[e.bucket] || !board.input.includes(e.card)) throw Error('Invalid move in trace');
                board.input = board.input.filter(id => id !== e.card);
                board.buckets[e.bucket].cards.push(e.card); board.active = [e.card];
                board.explanation = 'Insert card ' + values[e.card] + ' into bucket ' + board.buckets[e.bucket].label + '.';
            }
            if (e.op === 'compare') { board.active = e.cards; board.explanation = 'Compare ' + values[e.cards[0]] + ' and ' + values[e.cards[1]] + '.'; }
            if (e.op === 'swap') {
                const cards = board.buckets[e.bucket].cards; board.active = [cards[e.i],cards[e.j]];
                [cards[e.i],cards[e.j]] = [cards[e.j],cards[e.i]];
                board.explanation = 'Swap ' + board.active.map(id=>values[id]).join(' and ') + ' inside the bucket.';
            }
            if (e.op === 'collect') {
                board.active = [...board.buckets[e.bucket].cards]; board.output.push(...board.active); board.buckets[e.bucket].cards = [];
                board.explanation = 'Concatenate bucket ' + board.buckets[e.bucket].label + ' onto the output.';
            }
        }
        return board;
    }

    class Player {
        constructor(root) {
            this.root = root; this.kind = root.dataset.kind || 'buckets'; this.events = []; this.position = 0; this.timer = null;
            this.q = selector => root.querySelector(selector);
            this.bindEditor();
            // CodeMirror may be mounted after this problem is initialized.
            this.editorObserver = new MutationObserver(() => this.bindEditor());
            this.editorObserver.observe(root, {childList: true, subtree: true});
            this.q('.av-prev').onclick = () => this.seek(this.position - 1);
            this.q('.av-next').onclick = () => this.seek(this.position + 1);
            this.q('.av-timeline').oninput = e => this.seek(Number(e.target.value));
            const toggle = this.q('.av-debug');
            const setDebug = on => { toggle.setAttribute('aria-checked', on ? 'true' : 'false'); };
            setDebug(storage.read(DEBUG_STORAGE_KEY) === 'on');
            toggle.onclick = () => {
                const on = !this.debugOn(); setDebug(on);
                storage.write(DEBUG_STORAGE_KEY, on ? 'on' : 'off');
                this.showValues(this.position ? this.events[this.position - 1] : null);
            };
            // Without a trace to play, the play button runs the code first (a graded submission) and then plays it.
            this.q('.av-play').onclick = () => this.timer ? this.pause() : this.events.length ? this.play() : this.run();
            this.render();
        }
        code() {
            return this.editor ? this.editor.getValue() : this.q('textarea.code-editor').value;
        }
        bindEditor() {
            const editor = this.q('.CodeMirror')?.CodeMirror;
            if (editor && editor !== this.editor) {
                this.editor = editor;
                editor.on('change', () => this.invalidate(STALE_CODE_MESSAGE));
            }
            if (!this.inputBound) {
                this.q('textarea.code-editor').addEventListener('input', () => this.invalidate(STALE_CODE_MESSAGE));
                this.inputBound = true;
            }
        }
        invalidate(message) {
            this.pause(); this.events = []; this.position = 0; this.shown = null;
            this.q('.av-status').textContent = message;
            this.render();
        }
        run() {
            this.autoplay = true;
            this.invalidate('Running your code and tests…');
            document.querySelectorAll('.CodeMirror').forEach(el => el.CodeMirror.save());
            submitTask(false);
        }
        play() {
            if (!this.events.length) return;
            if (this.position === this.events.length) this.position = 0;
            this.setPlayButton(true);
            const delay = PLAY_DELAY;
            const tick = () => {
                this.position++; this.render();
                if (this.position >= this.events.length) this.pause();
                else this.timer = setTimeout(tick, delay);
            };
            this.timer = setTimeout(tick, delay);
        }
        pause() { clearTimeout(this.timer); this.timer = null; this.setPlayButton(false); }
        setPlayButton(playing) {
            const button = this.q('.av-play'), label = playing ? 'Pause' : this.events.length ? 'Play' : 'Run & visualize';
            button.title = label; button.setAttribute('aria-label', label);
            // Rerun + play when pressing it runs the code first; a plain play icon when there is a recording to play.
            const icons = playing ? ['fa-pause'] : this.events.length ? ['fa-play'] : ['fa-repeat', 'fa-play'];
            if (button.dataset.icons !== icons.join()) {
                button.dataset.icons = icons.join();
                button.replaceChildren(...icons.map(icon => { const i = element('i', 'fa ' + icon); i.setAttribute('aria-hidden', 'true'); return i; }));
                button.classList.toggle('av-rerun', icons.length > 1);
            }
        }
        seek(n) { this.pause(); this.position = Math.max(0, Math.min(n, this.events.length)); this.render(); }
        sameCode(code) {
            return typeof code === 'string' && code.replace(/\r\n?/g, '\n') === this.code().replace(/\r\n?/g, '\n');
        }
        // The saved code and its trace arrive in separate requests, in either order; whichever comes second triggers the load.
        restore() { if (this.feedback && this.sameCode(this.feedback.code)) this.load(this.feedback); }
        load(data) {
            this.pause();
            this.bindEditor();
            if (!this.sameCode(data.code)) {
                this.invalidate('This recording is from different or older code. Press play to run it again.');
                return;
            }
            if (!Array.isArray(data.events) || data.events.length > MAX_TRACE_EVENTS) throw Error('Invalid trace');
            this.events = data.events; this.position = 0; this.shown = null;
            this.q('.av-status').textContent = data.summary; this.render();
        }
        cardRects() {
            const rects = new Map();
            this.root.querySelectorAll('.av-card[data-id]').forEach(card => rects.set(card.dataset.id, card.getBoundingClientRect()));
            return rects;
        }
        // Slides every card that moved by one step from its old spot to its new one.
        slide(before) {
            if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
            this.root.querySelectorAll('.av-card[data-id]').forEach(card => {
                const from = before.get(card.dataset.id), to = card.getBoundingClientRect();
                if (!from || !to.width) return;
                const dx = from.left + from.width / 2 - (to.left + to.width / 2);
                const dy = from.top + from.height / 2 - (to.top + to.height / 2);
                if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
                card.style.zIndex = 5;
                // Two explicit keyframes: a lone keyframe would be treated as the *end* of the animation.
                const move = card.animate([
                    {transform: `translate(${dx}px, ${dy}px) scale(${from.width / to.width}, ${from.height / to.height})`},
                    {transform: getComputedStyle(card).transform}],
                    {duration: SLIDE_MS, easing: 'ease-in-out'});
                move.onfinish = move.oncancel = () => { card.style.zIndex = ''; };
            });
        }
        // Alternating the two line classes restarts the flash animation on every step.
        highlight(line) {
            this.bindEditor();
            const editor = this.editor;
            if (!editor) return;
            if (this.marked != null) {
                editor.removeLineClass(this.marked.line, 'background', this.marked.cls);
                this.marked = null;
            }
            if (!Number.isInteger(line) || line < 1 || line > editor.lineCount()) return;
            this.flash = !this.flash;
            this.marked = {line: line - 1, cls: this.flash ? 'av-line-a' : 'av-line-b'};
            editor.addLineClass(this.marked.line, 'background', this.marked.cls);
            editor.scrollIntoView({line: this.marked.line, ch: 0}, 60);
        }
        debugOn() { return this.q('.av-debug').getAttribute('aria-checked') === 'true'; }
        // Inline values at the end of each line of the running function, like a debugger shows them.
        showValues(step) {
            (this.valueMarks || []).forEach(mark => mark.clear());
            this.valueMarks = [];
            const editor = this.editor;
            if (!editor || !this.debugOn() || !step?.vars || !Array.isArray(step.scope)) return;
            const names = Object.keys(step.vars);
            for (let n = step.scope[0]; n <= Math.min(step.scope[1], editor.lineCount()); n++) {
                const text = editor.getLine(n - 1), code = text.split('#')[0];
                const used = names.filter(name => new RegExp('(?<![\\w.\'"])' + name + '(?![\\w\'"])').test(code));
                if (!used.length) continue;
                const label = element('span', 'av-val' + (step.op === 'error' && n === step.line ? ' av-val-error' : ''), used.map(name => name + ' = ' + step.vars[name]).join('   '));
                this.valueMarks.push(editor.setBookmark({line: n - 1, ch: text.length}, {widget: label, insertLeft: true}));
            }
        }
        cardValues() {
            const values = this.events.find(e => e.op === 'start')?.values || exampleCards;
            if (!Array.isArray(values) || values.length > MAX_CARDS) throw Error('Invalid cards');
            return values;
        }
        drawBuckets(board, values) {
            const area = this.q('.av-buckets'); area.replaceChildren();
            const startEvent = this.events.find(e => e.op === 'start');
            const created = this.events.filter(e => e.op === 'create').length;
            const bucketCount = Math.max(startEvent?.n || 0, created) || DEFAULT_BUCKET_COUNT;
            for (let i = 0; i < bucketCount; i++) {
                const bucket = board.buckets[i];
                const box = element('div', 'av-bucket' + (bucket ? '' : ' av-pending'));
                box.append(element('h4', '', bucket ? bucket.label : 'Bucket ' + (i + 1)));
                const cards = element('div', 'av-cards');
                drawCards(cards, bucket?.cards || [], values, board.active);
                box.append(cards); area.append(box);
            }
        }
        updatePseudocode(step) {
            const lit = PSEUDO_LINES[this.kind][step?.op] || [];
            this.root.querySelectorAll('.av-pseudo [data-line]').forEach(row => row.classList.toggle('av-ps-on', lit.includes(Number(row.dataset.line))));
        }
        updateControls() {
            const hasTrace = this.events.length > 0;
            this.q('.av-step').textContent = this.position + ' / ' + this.events.length;
            this.q('.av-timeline').max = this.events.length; this.q('.av-timeline').value = this.position;
            this.q('.av-prev').disabled = this.position === 0;
            this.q('.av-next').disabled = this.position === this.events.length;
            this.setPlayButton(Boolean(this.timer));
            this.q('.av-timeline').disabled = !hasTrace;
        }
        renderBoard() {
            const values = this.cardValues();
            const board = replay(this.events, this.position, values);
            drawCards(this.q('.av-input'), board.input, values, board.active);
            drawCards(this.q('.av-output'), board.output, values, board.active);
            this.drawBuckets(board, values);
            return board;
        }
        render() {
            const before = this.kind === 'buckets' && this.shown != null && Math.abs(this.position - this.shown) === 1 ? this.cardRects() : null;
            const board = this.renderBoard();
            if (before) this.slide(before);
            this.shown = this.position;
            const step = this.position ? this.events[this.position - 1] : null;
            this.highlight(step?.line);
            this.updatePseudocode(step);
            this.showValues(step);
            this.updateControls();
            this.q('.av-explanation').textContent = board.explanation;
        }
    }
    function getPlayer(key) {
        if (!players.has(key)) {
            const root = [...document.querySelectorAll('.algviz')].find(el => el.dataset.problem === key);
            if (root) players.set(key, new Player(root));
        }
        return players.get(key);
    }
    window.studio_init_template_algviz = function(well,pid,problem) { studio_init_template_code(well,pid,problem); };
    window.load_input_algviz = function(id,key,input) { load_input_code(id,key,input); const player = getPlayer(key);
        player?.invalidate('Press play to run this code, or select a saved submission.');
        player?.restore();
    };
    window.load_feedback_algviz = function(key,content) {
        load_feedback_code(key,content);
        const trace = document.getElementById('task_alert_' + key)?.querySelector('.algviz-trace');
        const player = getPlayer(key);
        if (trace && player) {
            try { player.feedback = JSON.parse(trace.dataset.trace); player.load(player.feedback);
                requestAnimationFrame(() => { player.render(); if (player.autoplay) player.play(); player.autoplay = false; }); }
            catch (error) { player.autoplay = false; player.pause(); player.events=[]; player.position=0; player.render(); player.q('.av-status').textContent = 'Could not load this operation trace. Run your code again.'; }
        }
    };
    // Bucket sort has its own heading: move the task's save/load/next buttons into it and drop INGInious's title row.
    function moveTaskButtons(root) {
        const title = document.querySelector('button[data-target="#task_context"]')?.closest('h2');
        const buttons = title?.querySelector('.pull-right');
        const heading = root.querySelector('.av-heading');
        if (!buttons || !heading) return;
        heading.append(buttons);
        title.classList.add('av-hidden-title');
    }
    document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('.algviz').forEach(root => {
        if (root.dataset.kind === 'buckets') moveTaskButtons(root);
        getPlayer(root.dataset.problem);
    }));
})();
