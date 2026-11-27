# Arhitektura i put do SaaS-a

Titlovi Studio je napravljen kao lokalni program, ali sa slojevima koji omogućavaju da se
pretvori u SaaS bez prepisivanja: za to se dodaju nove implementacije interfejsa.

```
static/index.html          UI (čist JS). Grupisanje reči u titlove, pregled uživo
        │  REST /api/v1 (JSON, polling poslova)
titlovi/api/routes.py      tanak HTTP sloj: validacija -> servis/posao -> JSON
titlovi/services/          projekti (CRUD, upload) + pipeline (obrada, prevod, render)
titlovi/core/              čista domena, bez Flask-a: media, transcribe, translate,
                           translit, subtitles (ASS/SRT), render, fonts, languages
titlovi/infra/             zamenljive implementacije:
   storage.py   Storage      -> LocalStorage (projekti/)       | SaaS: S3/R2Storage
   jobs.py      JobQueue     -> ThreadJobQueue (niti u procesu) | SaaS: RQ/Celery + Redis
   auth.py      Identity     -> uvek "local"                    | SaaS: JWT/sesija -> workspace
titlovi/config.py          AppConfig (env: TITLOVI_MODE, _PORT, _PROJECTS_DIR, ...) + SettingsStore
titlovi/app.py             app factory: ovde se biraju implementacije
```

## Ključne odluke
- **Pregled = render.** Grupe titlova pravi samo frontend (`buildGroups`), a backend ih
  dobija gotove za MP4/SRT/ASS. Pravila za vreme aktivne reči ista su u JS-u
  (`activeIndex`) i u Pythonu (`word_spans`). CSS koristi izmerenu libass metriku
  (`fonts.json`: odnos veličine, baseline, visina reda). Kutija je libass BorderStyle 4, i
  JS je crta po istoj geometriji. `tools/test_preview.py` to proverava piksel po piksel.
- **Podaci su reči, ne titlovi.** `projekat.json` čuva reči sa vremenom (`w, s, e, seg, p`)
  za original i prevod. Titlovi se izvode iz reči i stila, pa promena stila (maks. reči,
  karaktera) nikad ne kvari tekst.
- **Prevod po Whisper segmentima.** Vreme segmenta se raspodeljuje na prevedene reči po
  dužini, pa i reč-po-reč animacija radi na prevodu.
- **Poslovi su funkcije `JobContext -> rezultat`** (`services/pipeline.py`), bez zavisnosti
  od HTTP-a. Isti kod se može pokrenuti u RQ/Celery workeru.
- **Workspace je svuda prisutan** (`current_workspace()`, `ProjectService(storage, ws)`,
  `Job.workspace`), za sada sa jednim korisnikom („local“).

## Koraci za SaaS
1. **Auth** (`infra/auth.py`): `current_identity()` čita JWT/sesiju (npr. Clerk, Auth0,
   Supabase) i vraća `Identity(user_id, workspace_id, plan)`. `TITLOVI_MODE=server`.
2. **Baza**: metapodaci projekata i podešavanja po workspace-u u Postgres (umesto
   `projekat.json` i `podesavanja.json`). Za to se pravi `ProjectRepository` iza istog interfejsa
   kao `ProjectService.get/mutate/list`.
3. **Skladište**: `S3Storage(Storage)`. Upload ide direktno u bucket preko presigned URL-a,
   a `workdir()` na workeru preuzme video u lokalni temp i posle vrati `izvoz/`.
4. **Red poslova**: `RqJobQueue(JobQueue)` sa Redis-om. Workeri rade na GPU mašinama
   (CUDA float16 je već podržan), a Whisper i NLLB modeli ostaju u memoriji workera.
   API i frontend se ne menjaju (polling `/api/v1/jobs/<id>`; kasnije SSE).
5. **Kvote i naplata**: minuti obrade po planu (`Identity.plan`), proveravaju se u `submit()`
   pre `process`/`render`. Stripe webhook menja plan.
6. **Server**: `gunicorn "titlovi.app:create_app()"` iza nginx-a, statika i fontovi na CDN-u,
   a `MAX_CONTENT_LENGTH` i limit trajanja videa idu po planu.
7. **Prevod u SaaS-u**: neslužbeni Google endpoint nije za produkciju sa mnogo korisnika.
   **NLLB-200 je CC-BY-NC 4.0, dakle samo za nekomercijalnu upotrebu**, pa ga plaćeni SaaS ne sme koristiti.
   Za komercijalnu verziju postoje tri opcije iza istog `translate_words()`: MADLAD-400 (Apache 2.0, CTranslate2),
   Opus-MT / MarianMT (CC-BY 4.0, po paru jezika) ili plaćeni Google/DeepL API.
