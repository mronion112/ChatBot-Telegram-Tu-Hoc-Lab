# Taste — user preferences

- Prefers deterministic rules and native platform features (Telegram native UI, DB constraints, cron) over LLM calls; AI is an optional layer that can be turned on/off via API key and must always fall back cleanly to rules/templates. Confidence: 0.8
- Wants user-facing bot copy to be friendly, cute, and easy for non-technical end customers to understand (no CLI jargon or engineer-speak in UX text). Confidence: 0.6
- Does not want Vercel Cron used for scheduled jobs (Hobby plan rejects sub-daily expressions and breaks the build); prefers an external scheduler such as a GitHub Actions workflow hitting the cron endpoint with a Bearer secret. Confidence: 0.65
- Expects multi-language support (Vietnamese, English, Russian) with UI strings extracted into locales/*.json and a fallback to Vietnamese. Confidence: 0.55
