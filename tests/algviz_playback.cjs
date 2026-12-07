// Integration regression: NODE_PATH=<playwright installation>/node_modules node tests/algviz_playback.cjs
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
(async () => {
    const browser = await chromium.launch({headless: true, channel: 'chromium', executablePath: process.env.ALGVIZ_CHROME || undefined});
    try {
        const page = await browser.newPage();
        const url = (process.env.ALGVIZ_URL || 'http://localhost:8080') + '/course/algorithm-lab/bucket-sort';
        await page.goto(url);
        await page.locator('input[name=login]').fill(process.env.ALGVIZ_USERNAME || 'superadmin');
        await page.locator('input[name=password]').fill(process.env.ALGVIZ_PASSWORD || 'superadmin');
        await Promise.all([
            page.waitForNavigation(),
            page.locator('button[type=submit],input[type=submit]').first().click(),
        ]);
        await page.goto(url);
        const source = `def bucket_sort(A, n):
    B = [create_bucket() for i in range(n)]
    for i in range(len(A)):
        insert(A[i], B[n * A[i] // 10])
    for i in range(n):
        insertion_sort(B[i])
    return concatenate(B)
`;
        const edit = code => page.evaluate(code => document.querySelector('.CodeMirror').CodeMirror.setValue(code), code);
        await edit(source);
        await page.locator('.av-play').click();
        await page.waitForFunction(() => document.querySelector('.av-status').textContent.includes('7/7 tests passed'), {}, {timeout: 65000});
        assert.equal(await page.locator('.av-play').isEnabled(), true);
        // A fresh run starts playing by itself.
        await page.waitForFunction(() => !document.querySelector('.av-step').textContent.startsWith('0 /'), {}, {timeout: 5000});
        assert.equal(await page.locator('.av-play').getAttribute('aria-label'), 'Pause');
        await edit(source.replace('    for i in range(n):\n        insertion_sort(B[i])\n', ''));
        assert.match(await page.locator('.av-status').innerText(), /Code changed/);
        for (const selector of ['.av-next', '.av-prev', '.av-timeline']) {
            assert.equal(await page.locator(selector).isDisabled(), true, selector);
        }
        // Without a trace, play runs the code instead.
        assert.equal(await page.locator('.av-play').getAttribute('aria-label'), 'Run & visualize');
        await page.waitForTimeout(1000);
        assert.equal(await page.locator('.av-step').innerText(), '0 / 0');
        assert.equal(await page.locator('.av-output .av-card').count(), 0);
        await page.locator('.av-play').click();
        await page.waitForFunction(() => document.querySelector('.av-status').textContent.includes('Sort each bucket'), {}, {timeout: 65000});
        assert.equal(await page.locator('.av-play').isEnabled(), true);
        await page.locator('.av-timeline').evaluate(el => { el.value = el.max; el.dispatchEvent(new Event('input')); });
        const output = await page.locator('.av-output .av-card').evaluateAll(cards => cards.map(card => Number(card.dataset.value)));
        assert.notDeepEqual(output, [...output].sort((a,b) => a-b));
        assert.equal(output.length, 12);
        // The last step is a concatenate step: pseudocode lines 8-9 are marked.
        assert.deepEqual(await page.locator('.av-pseudo .av-ps-on').evaluateAll(rows => rows.map(r => r.dataset.line)), ['8', '9']);
        await edit(source + `
def insertion_sort(bucket):
    for i in range(1, len(bucket)):
        j = i
        while j > 0 and compare(bucket[j - 1], bucket[j]) > 0:
            swap(bucket, j - 1, j)
            j -= 1
`);
        await page.locator('.av-play').click();
        await page.waitForFunction(() => document.querySelector('.av-status').textContent.includes('7/7 tests passed'), {}, {timeout: 65000});
        await page.locator('.av-timeline').evaluate(el => { el.value = el.max; el.dispatchEvent(new Event('input')); });
        const customOutput = await page.locator('.av-output .av-card').evaluateAll(cards => cards.map(card => Number(card.dataset.value)));
        assert.deepEqual(customOutput, [1,1,2,3,3,4,5,6,7,8,8,9]);
        await page.getByText('Operation reference', {exact: true}).click();
        assert.match(await page.locator('.av-code details').first().innerText(), /Define your own insertion_sort/);
        // Saved traces also have to match the restored source code.
        await page.reload();
        await page.waitForSelector('#submissions .submission');
        await page.waitForTimeout(3000); // let the task page finish initializing before opening a submission
        await page.locator('#submissions .submission').first().click();
        await page.waitForFunction(() => document.querySelector('.av-status').textContent.includes('tests passed'), {}, {timeout: 15000});
        assert.equal(await page.locator('.av-play').isEnabled(), true);
        // Opening a saved submission must not autoplay.
        await page.waitForTimeout(1500);
        assert.equal(await page.locator('.av-step').innerText().then(s => s.startsWith('0 /')), true);
        assert.equal(await page.locator('.av-play').getAttribute('aria-label'), 'Play');
        console.log('PASS: editing stops playback, clears stale cards, disables controls; provided and custom insertion sort, rerunning and saved playback work.');
    } finally {
        await browser.close();
    }
})().catch(error => { console.error(error); process.exit(1); });
