# StatTool

Automatic statistical analysis, multivariate methods and design of experiments for tabular data.
See [PLAN.md](PLAN.md) for the full architecture and roadmap.

```
apps/web         Next.js 16 app (Auth0, Prisma/Postgres, UI)
services/stats   FastAPI statistics service (pandas, SciPy, …)
```

## Phase 1 status
- Auth0 login/logout; app users are created on first login
- Projects with Owner / Editor / Viewer roles; owners add members by searching StatTool users (never the Auth0 tenant)
- Dataset upload (CSV/TSV/XLSX, 4 MB): parsed once and stored as a Parquet table in Postgres, with the original file's SHA-256 for reproducibility
- Automatic profiling: column types (with reasons), missingness, descriptives, normality test chosen by n, correlation (Pearson or Spearman chosen from normality), data-quality warnings, preview
- In-app notifications (bell polls every 10 s + dashboard feed)

## Phase 2 status
- Analyses run in the background (Next.js `after()` → stats service); members get an in-app notification when a run finishes
- **Outliers**: IQR, MAD, generalized ESD, MCD-Mahalanobis, Isolation Forest, LOF; method auto-selected from dimensionality, normality (within groups when grouped) and n; agreement table; user confirms exclusions, which later analyses can reuse
- **Compare groups**: t / Welch / Mann-Whitney, one-way ANOVA + Tukey, Welch ANOVA + Games-Howell, Kruskal-Wallis + Dunn (Holm), paired t / Wilcoxon, RM-ANOVA (Greenhouse-Geisser) / Friedman, 2–3-way ANOVA (Type II/III, HC3-robust, Box-Cox fallback) with post hoc and interaction plots; every choice is explained
- **Regression**: OLS (HC3 when heteroscedastic), logistic, Poisson / negative binomial, linear mixed model (random intercept); VIF, Cook's distance, residual and Q-Q plots
- **Correlation**: Pearson or Spearman (auto), CIs, Holm-adjusted p-values
- Stats tests: `services/stats/tests` (one-way ANOVA and Tukey checked against R's PlantGrowth results)

## Phase 3 status
- **PCA**: auto scaling, component count (80% variance vs Kaiser), Bartlett + KMO suitability, biplot, scree, loadings, Hotelling T² / Q-residual influence plot
- **PLS / PLS-DA**: components by cross-validation (SIMCA 0.0975 rule), VIP, permutation test, CV confusion matrix, green/amber/red trust verdict
- **Clustering**: k-means vs Ward for k = 2–10 chosen by silhouette, dendrogram, cluster profiles, adjusted Rand index vs known groups
- Tests: PCA reproduces published iris variance (72.96 % / 22.85 %)

## Phase 4 status
- **Pipelines**: reusable, ordered steps (outliers, significance, regression, correlation, PCA, PLS, clustering) saved per project; one-click "standard assessment" template
- Significance steps take several responses and run one comparison each; outlier steps can exclude their suggested rows from every later step (recorded on the run)
- Runs check the dataset has every column first, execute in the background, show a live step timeline with one-line summaries, and notify members when done

## Phase 5 status (design of experiments)
- **Design advisor**: from the goal (screening / optimisation / not sure), number of factors, run budget and whether factors can go past their range, recommends a design and lists runs, model terms, residual and pure-error degrees of freedom, resolution and detectable effect size for every option. Centre points are trimmed to fit a tight budget.
- **Designs**: full factorial, regular fractional factorial (resolution III-V, with alias table), Plackett-Burman, central composite (rotatable, face-centred, inscribed), Box-Behnken and D-optimal (coordinate exchange) for budgets standard designs do not fit. Randomised run order from a seed; CSV run sheet.
- **Analysis**: effects, Lenth's method and half-normal plot for unreplicated designs, quadratic response-surface models, ANOVA, lack of fit, curvature test, R² / adjusted / predicted R², adequate precision, Box-Cox, stationary point and canonical analysis, interactive contour and 3D surface, desirability optimisation with confidence and prediction intervals.
- **Trust verdict** (green / amber / red) from residual df, model F-test, lack of fit, predicted-vs-adjusted R², adequate precision, normality, constant variance, outliers/influence, VIF, curvature, aliasing and whether the optimum lies inside the tested region, with advice for each failure.
- Verified against Montgomery's 2^4 filtration example (all 15 effects, Lenth PSE 2.625) and the two-factor CCD example (coefficients and stationary point 80.21 at (0.389, 0.306)).
- Not included: definitive screening designs (they need conference matrices that pyDOE3 does not provide) and blocking.

## Phase 6 status (power, citations; reports pending)
- **Power & sample size** (`/power`): solve for n, power or detectable effect for two-sample / paired / one-sample t-tests, one-way ANOVA, multiple regression (overall F) and correlation, plus replication needed for a 2-level factorial. Power curve and effect-size conventions. Checked against Cohen's published tables (d = 0.5 gives 64 per group; f = 0.25 with 3 groups gives 159 total).
- **Citing page** (`/citations`): live library versions with APA and BibTeX for each; **methods paragraph** on every finished run, built from the decisions that analysis recorded.
- Not yet: PDF/DOCX report export, saved power calculations, power for DoE effects other than a 2-level factorial.

## Run with Docker Compose
1. In Auth0, create a **Regular Web Application**:
   - Allowed Callback URLs: `http://localhost:3000/auth/callback`
   - Allowed Logout URLs: `http://localhost:3000`
2. `cp .env.example .env` and fill `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET`, plus random values for `AUTH0_SECRET` and `INTERNAL_API_KEY` (`openssl rand -hex 32`).
3. `docker compose up -d --build`
4. Open http://localhost:3000.

Compose runs Postgres, the stats service, a one-shot `migrate` job and the web app.

## Local development without Docker for the app code
```bash
docker compose up -d db stats
cd apps/web && cp ../../.env .env && npm install && npx prisma migrate deploy && npm run dev
```
Stats service tests:
```bash
cd services/stats && python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt && .venv/Scripts/pytest
```

E2E smoke tests (Playwright; Auth0 needs a real tenant so they cover public pages and the auth gate):
```bash
cd apps/web && npx playwright install chromium && E2E_BASE_URL=http://localhost:3000 npm run test:e2e
```
CI (`.github/workflows/ci.yml`) runs the stats tests, the web typecheck and the E2E smoke tests on every PR.

## Production
- **Web**: Vercel, root `apps/web`. Set the env vars from `.env.example`. The Vercel Neon integration sets `DATABASE_URL` (pooled, used by the app) and `DATABASE_URL_UNPOOLED` (direct, used by migrations). Production deploys run `prisma migrate deploy` automatically via the `vercel-build` script (preview deploys skip it); leave the Vercel Build Command at its default so that script is used.
- **Stats**: Render free web service, defined in `render.yaml` (Docker build of `services/stats`, listens on `$PORT`). In Render: New → Blueprint → this repo, and enter `INTERNAL_API_KEY` when prompted. On Vercel, set the same `INTERNAL_API_KEY` and point `STATS_API_URL` at the `https://….onrender.com` URL. The free instance (512 MB, 0.1 CPU) sleeps after 15 minutes idle, so the first request afterwards takes about a minute. It redeploys after CI passes on commits that touch `services/stats`.
- **Files**: none. Uploads are parsed and the table is stored in Neon (uploads are limited to 4 MB by Vercel's request size cap).
