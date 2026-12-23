# ConstiChat frontend

The ConstiChat web app, built with Next.js 16 (App Router), Tailwind CSS 4
and shadcn/ui. Setup, the architecture and the API are covered in the
[main README](../README.md).

```
npm install
npm run dev      # http://localhost:3000 (the API must run on 127.0.0.1:8000)
npm run lint
npx tsc --noEmit
```

From the repo root, `make web` runs the app on its own and `make dev` runs
it together with the API.

## Where things are

| Path | What it is |
|---|---|
| `src/app/page.tsx` | The chat page |
| `src/app/documents/page.tsx` | The documents page: upload, list, delete |
| `src/lib/api.ts` | Every call to the backend, and the reader for the `/chat` event stream |
| `src/lib/use-chat.ts` | Chat state: the conversation, streaming, stopping, retrying |
| `src/lib/citations.ts` | Turns `[Art. 27]` in an answer into clickable citations |
| `src/lib/threads.ts` | Which Part of the Constitution an article belongs to, and its thread colour |
| `src/components/stitch.tsx` | The running stitch: the dashed thread used for seams, swatches and the citation thread |
| `src/components/icons.tsx` | The app's own icons (no icon library) |
| `src/components/chat/` | Messages, the composer, citation notes, the article panel |
| `src/components/documents/` | The drop zone and the document rows |
| `src/app/globals.css` | Colours, type and the light and dark themes |

The browser talks to the API directly; set `NEXT_PUBLIC_API_URL` in
`.env.local` if it runs somewhere other than `http://127.0.0.1:8000`. The
gateway key never reaches the browser: only the backend calls the model.
