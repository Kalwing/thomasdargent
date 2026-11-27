document.addEventListener('DOMContentLoaded', () => {
	const lightSwitch = document.getElementById('light-switch');
	lightSwitch.checked = document.documentElement.classList.contains('dark');
	console.log(lightSwitch);

	lightSwitch.addEventListener('change', () => {
		console.log('Turn the light', lightSwitch);
		// const { checked } = lightSwitch;
		// lightSwitch.checked = checked;

		if (lightSwitch.checked) {
			document.documentElement.classList.add('dark');
			localStorage.setItem('dark-mode', true);
		} else {
			document.documentElement.classList.remove('dark');
			localStorage.setItem('dark-mode', false);
		}
	});
});
