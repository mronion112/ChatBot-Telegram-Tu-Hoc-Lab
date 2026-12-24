# Taste — user preferences
- Prefers deterministic rules and native platform features (Telegram native UI, DB constraints, cron) over LLM calls; AI is an optional layer that can be turned on/off via API key and must always fall back cleanly to rules/templates. Confidence: 0.8
- Wants user-facing bot copy to be friendly, cute, and easy for non-technical end customers to understand (no CLI jargon or engineer-speak in UX text). Confidence: 0.7
- When finishing a feature, explicitly asks to prioritize ease of use and user-friendliness (guided onboarding, inline help, clear "what to do next" hints) over extra technical features. Confidence: 0.7
- Wants end-user documentation delivered as Word `.docx` files (not markdown) for non-technical readers: no jargon, numbered steps, exact button names, short Q&A/caveat sections; one file per language, linked from the README. Confidence: 0.8
- Does not want Vercel Cron used for scheduled jobs (Hobby plan rejects sub-daily expressions and breaks the build); prefers an external scheduler such as a GitHub Actions workflow hitting the cron endpoint with a Bearer secret. Confidence: 0.65
- Prefers the assistant to survey the repo and ask all clarifying questions/blockers up front before writing any code, rather than guessing or starting immediately. Confidence: 0.6
- Expects multi-language support (Vietnamese, English, Russian) with UI strings extracted into locales/*.json and a fallback to Vietnamese. Confidence: 0.55
- Prefers work to be committed directly on `main` rather than on a feature branch. Confidence: 0.6
- Deploys on Vercel and wants backend API and frontend (including small admin pages) served from the same Vercel project/repo rather than splitting the UI into a separate frontend project. Confidence: 0.65
