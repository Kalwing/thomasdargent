# thomasdargent.com

![CI Tests Workflow](https://github.com/Kalwing/thomasdargent/actions/workflows/main.yml/badge.svg)

![Screenshot of the homepage in light and dark mode](./screenshot.png)

## About the Website

This website is my little corner of the word wide web, where I:

- Write blog posts about programming, scientific research, personal projects, and everything that I deemed worth sharing at the time.
- Maintain a portfolio section showcasing my professional and creative work.
- Experiment with unknown technologies to stay on top of it
- Host mini-projects and interactive tools.

Feel free to explore, read, and interact!

## Technology Stack

- **Frontend**: HTML, CSS, JavaScript, Typescript, Vue.js (for interactive components)
- **Backend**: Flask (Python) for dynamic features
- **Static Site Generation**: Jupyter notebook to HTML with Quarto
- **Styling**: Tailwind CSS
- **Bundler**: Parcel
- **Hosting**: Digital Ocean
- **Testing**: Axe-core and Pa11y for accessibility and browser tests, Pytest for server-side testing

## Setup Instructions

If someone try to to use some of this as a basis for something else...

### Prerequisites

- [Node.js](https://nodejs.org/) and npm
- [Python 3.12](https://www.python.org/) for backend

### Steps

1. Clone the repository
2. Install dependencies for the static website: `npm install`
3. Run the static website locally:

- `npm run watchCSS`: to update the tailwind file if you change classes inside a html file
- `npm run devBundle`: to launch the development server of parcel (and display static pages)
- `npm run devFlask`: to run the development server of Flask

4. Run:

- `npm run buildBundle`: to build the static files, and put everything in a dist folder
- `npm run fullBuild`: same thing if you edited or wrote a new article

5. Deploy: see [Deployment](#deployment).

### Adding quotes remotely

`/api/quotes/add` is a small form to add quotes from anywhere. It has no auth of its own: protect it in Caddy (hash from `caddy hash-password`):
New quotes go to an inbox file (`quotes_inbox.json` next to `dist/`, or `$QUOTES_INBOX`), which deploys don't touch, and are served right away. The Flask process needs write access to that folder.

- Each deploy from CI commits the inbox quotes to `public/data/quotes.json`, then the server drops them from the inbox once they are live.
- `/api/quotes/add?view=list` (Browse tab) lists all quotes with search and tag filters, behind the same password.
- `npm run pullQuotes`: copies the server inbox into your local `public/data/quotes.json` (to edit them before they are committed).

## Deployment

Every push to `main` (or "Run workflow" in the Actions tab) runs the tests, then the `deploy` job of `.github/workflows/main.yml`:

1. fetches the server's quote inbox, merges it into `public/data/quotes.json`, and commits and pushes it if it changed (`git pull` before editing quotes locally);
2. builds `dist/` (articles are not re-rendered: commit the Quarto output);
3. sends `dist/` + `flask_app/` to the server's `receive-release`, which unpacks it in `releases/<commit>/`, switches the `current` symlink atomically, prunes the inbox and rewrites `.update` (the watcher restarts Flask);
4. checks the site answers, and rolls back to the previous release otherwise.

CI is the only way to deploy: what ships is always `origin/main`, built on GitHub, never a local tree. To redeploy without pushing, from any computer (needs the GitHub CLI, `gh auth login`):

- `npm run deploy`: starts the workflow on `main` and follows the run.

Only CI removes quotes from the server inbox, after committing them, so a quote never lives only on one computer. `npm run pullQuotes` only copies the inbox, it is safe anywhere.

To roll back by hand (the server runs one release or rollback at a time):

- `ssh kalwing bin/receive-release list`, `ssh kalwing bin/receive-release rollback [release]`

### One-time setup

Install the receiver on the server (again each time `scripts/receive-release.sh` changes, CI cannot update it):

```sh
scp scripts/receive-release.sh kalwing:receive-release.sh
ssh kalwing 'mkdir -p ~/bin && mv ~/receive-release.sh ~/bin/receive-release && chmod +x ~/bin/receive-release'
```

The first CI deploy moves the site in place to `releases/initial` and switches to the new layout (`receive-release setup`, which can also be run by hand first: `ssh kalwing bin/receive-release setup`).

Caddy and the Flask service keep using `dist/` and `flask_app/`, now symlinks to the live release. The inbox stays at `quotes_inbox.json`, shared by all releases. Safest is to also set `Environment=QUOTES_INBOX=/var/www/thomasdargent/quotes_inbox.json` in the service unit.

CI key: `ssh-keygen -t ed25519 -f deploy_key -N ''`, then add to the server's `~/.ssh/authorized_keys` on one line:

```
restrict,command="/home/<user>/bin/receive-release" ssh-ed25519 AAAA... github-deploy
```

This key can run `receive-release` and nothing else (no shell, no forwarding).

On GitHub, Settings > Environments > `production` (add yourself as required reviewer to approve each deploy, if wanted):

- secrets `DEPLOY_SSH_KEY` (content of `deploy_key`), `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_KNOWN_HOSTS` (output of `ssh-keyscan <host>`, check it against the server's own keys);
- variable `SITE_URL`, e.g. `https://thomasdargent.com` (no trailing slash).

If `main` is protected, allow GitHub Actions to push to it, or the quote commit will be refused.

## Contributing

Uh... I guess contact me?

## License

This project is licensed under the GNU General Public License v3.0. See the [LICENSE](COPYING) file for details.

## Contact

If you have any questions, suggestions, or just want to say hi, feel free to reach out:

- Email: thomas@dargent.xyz
- LinkedIn: [Thomas Dargent](https://www.linkedin.com/in/thomas-dargent1/)