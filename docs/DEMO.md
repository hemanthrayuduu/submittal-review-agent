# The demo site

The app needs Python, Postgres and a model key. The demo needs none of them: it is the same screens over eight recorded
reviews of the made-up library project in `gate/`. A visitor can read the evidence, decide, and get the letter. What they
decide stays in their own browser. They cannot upload files.

`submittal demo` runs the real app on the gate's recorded answers and saves what it says, so it asks no model. If a
prompt has changed since the last recording, it stops with an error.

The site is called `submittal-review-agent` on Netlify. The first time, connect this folder to it with
`netlify link --name submittal-review-agent`.

```bash
npm --prefix web ci --ignore-scripts
npm --prefix web run build:demo
uv run submittal demo                         # writes web/dist-demo/demo
npx vite preview web --outDir dist-demo       # look at it on this computer
netlify deploy --dir web/dist-demo         # a draft link
netlify deploy --dir web/dist-demo --prod  # the real address
```

Three things differ from the app. The first screen explains the tool to a visitor (`web/src/demo/StartScreen.tsx`), with
one recorded check chosen from the data and not written by hand. The letter is written in the browser by `web/src/demo/letter.ts`, and
`web/src/demo/letters.json` holds it to the same text as `letter.py`. Search looks for the words themselves, not for
their meaning.
