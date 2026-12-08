// Search and tag filters of /quotes/add?view=list (needs the Flask dev server running)
const assert = require('node:assert');
const puppeteer = require('puppeteer');

const URL_LIST = 'http://127.0.0.1:5000/quotes/add?view=list';

(async () => {
	const browser = await puppeteer.launch({
		headless: true,
		args: [`--no-sandbox`, `--disable-setuid-sandbox`, `--disable-features=BackForwardCache`],
	});
	try {
		const page = await browser.newPage();
		await page.goto(URL_LIST);

		const visible = () =>
			page.$$eval('#quotes > li:not([hidden])', (cards) =>
				cards.map((c) => ({ tags: c.dataset.tags.split(' '), text: c.textContent })),
			);
		const search = (text) =>
			page.$eval(
				'#search',
				(el, value) => {
					el.value = value;
					el.dispatchEvent(new Event('input', { bubbles: true }));
				},
				text,
			);

		const total = (await visible()).length;

		await search('ARRETER valerie'); // case, accents, word order, author + text
		let found = (await visible()).length;
		assert(found >= 1 && found < total, `accents/order: ${found} of ${total}`);

		await search('anyone’s'); // curly typed, straight in data
		found = (await visible()).length;
		assert(found >= 1 && found < total, `curly quote: ${found} of ${total}`);

		// look-alike characters: ligature, ellipsis, dashes
		for (const query of ['dœs', '...', '–nothing—']) {
			await search(query);
			found = (await visible()).length;
			assert(found >= 1 && found < total, `look-alike ${query}: ${found} of ${total}`);
		}

		await search('<br'); // markup is not searchable
		assert.strictEqual((await visible()).length, 0);
		assert.strictEqual(await page.$eval('#empty', (el) => el.hidden), false);

		await search('');
		assert.strictEqual((await visible()).length, total);
		assert.strictEqual(await page.$eval('#empty', (el) => el.hidden), true);

		// Words on both sides of a line break stay separate words
		const broken = await page.$$eval('#quotes > li', (cards) => {
			for (const [index, card] of cards.entries()) {
				const br = card.querySelector('.text br');
				const before = br?.previousSibling?.textContent.trim().split(/\s+/).pop();
				const after = br?.nextSibling?.textContent.trim().split(/\s+/)[0];
				if (before && after) return { index, query: `${before} ${after}`, glued: before + after };
			}
		});
		assert(broken, 'no quote with a line break in the data');
		const isShown = () => page.$$eval('#quotes > li', (c, i) => !c[i].hidden, broken.index);
		await search(broken.query);
		assert(await isShown(), `line break: ${broken.query}`);
		await search(broken.glued);
		assert(!(await isShown()), `glued words: ${broken.glued}`);
		await search('');

		await page.click('label:has(input[value="political"])');
		await page.click('label:has(input[value="anarchism"])');
		const both = await visible();
		assert(both.length >= 1 && both.length < total, `tags: ${both.length}`);
		assert(both.every((c) => c.tags.includes('political') && c.tags.includes('anarchism')));
		assert.strictEqual(
			await page.$eval('#count', (el) => el.textContent),
			`${both.length} / ${total}`,
		);

		// Fields restored by the browser on back navigation are applied
		await page.goto(URL_LIST);
		await page.click('label:has(input[value="vegan"])');
		await page.goto('http://127.0.0.1:5000/quotes/add');
		await page.goBack({ waitUntil: 'load' });
		assert(await page.$eval('input[value="vegan"]', (el) => el.checked), 'chip not restored');
		const restored = await visible();
		assert(restored.length < total, `restored chip not applied: ${restored.length}`);
		assert(restored.every((c) => c.tags.includes('vegan')));

		console.log('Browse search and filters passed!');
	} finally {
		await browser.close();
	}
})().catch((error) => {
	console.error(error);
	process.exit(1);
});
