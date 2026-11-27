import { LeaderLine } from './leader-line.min.js';

const brevo_1 = document.getElementById('brevo-part-1');
const brevo_2 = document.getElementById('brevo-part-2');

window.addEventListener('load', async () => {
	// Wait for web fonts so the line is drawn against the final layout
	await document.fonts.ready;
	const line = new LeaderLine(brevo_1, brevo_2, { dash: true, color: '#17a1c5', path: 'fluid' });
	line.startSocketGravity = [100, -10];

	// Keep the line attached when the layout shifts (portfolio gallery, theme switch...)
	new ResizeObserver(() => line.position()).observe(document.body);
});
// var ld_1 = document.getElementById('ld-part-1')
// var ld_2 = document.getElementById('ld-part-2')
// setTimeout(() => {
// 	line = new LeaderLine(ld_1, ld_2, { dash: true, color: '#db8bc3', path: 'fluid' })
// 	line.setOptions({ startSocket: 'left' })
// 	line.startSocketGravity = [-130, 50]
// }, 300)
