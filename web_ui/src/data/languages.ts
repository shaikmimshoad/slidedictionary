import type { LanguageCode, LanguageOption } from '../types';

export const AUTO_DETECT_LANGUAGE: LanguageOption = {
  code: 'auto',
  name: 'Auto-detect from file',
  nativeName: 'Detects source language automatically',
  script: 'Automatic',
  note: 'Reads the uploaded PDF script automatically',
};

/**
 * Complete 22-language catalog supported by Slide Dictionary.
 */
export const SUPPORTED_LANGUAGES: LanguageOption[] = [
  { code: 'as', name: 'Assamese', nativeName: 'অসমীয়া', script: 'Bengali-Assamese' },
  { code: 'bn', name: 'Bengali', nativeName: 'বাংলা', script: 'Bengali' },
  { code: 'brx', name: 'Bodo', nativeName: 'बड़ो', script: 'Devanagari' },
  { code: 'doi', name: 'Dogri', nativeName: 'डोगरी', script: 'Devanagari' },
  { code: 'en', name: 'English', nativeName: 'English', script: 'Latin', note: 'Pivot / source / target language' },
  { code: 'gu', name: 'Gujarati', nativeName: 'ગુજરાતી', script: 'Gujarati' },
  { code: 'hi', name: 'Hindi', nativeName: 'हिन्दी', script: 'Devanagari' },
  { code: 'kn', name: 'Kannada', nativeName: 'ಕನ್ನಡ', script: 'Kannada' },
  { code: 'ks', name: 'Kashmiri', nativeName: 'کٲشُر / कॉशुर', script: 'Perso-Arabic / Devanagari', rtl: true },
  { code: 'kok', name: 'Konkani', nativeName: 'कोंकणी', script: 'Devanagari' },
  { code: 'mai', name: 'Maithili', nativeName: 'मैथिली', script: 'Devanagari' },
  { code: 'ml', name: 'Malayalam', nativeName: 'മലയാളം', script: 'Malayalam' },
  { code: 'mni', name: 'Manipuri (Meitei)', nativeName: 'ꯃꯩꯇꯩꯂꯣꯟ', script: 'Meitei Mayek' },
  { code: 'mr', name: 'Marathi', nativeName: 'मराठी', script: 'Devanagari' },
  { code: 'ne', name: 'Nepali', nativeName: 'नेपाली', script: 'Devanagari' },
  { code: 'or', name: 'Odia', nativeName: 'ଓଡ଼ିଆ', script: 'Odia' },
  { code: 'pa', name: 'Punjabi', nativeName: 'ਪੰਜਾਬੀ', script: 'Gurmukhi' },
  { code: 'sat', name: 'Santali', nativeName: 'ᱥᱟᱱᱛᱟᱲᱤ', script: 'Ol Chiki' },
  { code: 'sd', name: 'Sindhi', nativeName: 'سنڌي / सिन्धी', script: 'Perso-Arabic / Devanagari', rtl: true },
  { code: 'ta', name: 'Tamil', nativeName: 'தமிழ்', script: 'Tamil' },
  { code: 'te', name: 'Telugu', nativeName: 'తెలుగు', script: 'Telugu' },
  { code: 'ur', name: 'Urdu', nativeName: 'اردو', script: 'Perso-Arabic', rtl: true },
];

export const SOURCE_LANGUAGE_OPTIONS: LanguageOption[] = [
  AUTO_DETECT_LANGUAGE,
  ...SUPPORTED_LANGUAGES,
];

export const TARGET_LANGUAGE_OPTIONS: LanguageOption[] = [...SUPPORTED_LANGUAGES];

export function getLanguageByCode(code: LanguageCode): LanguageOption {
  if (code === 'auto') return AUTO_DETECT_LANGUAGE;
  return SUPPORTED_LANGUAGES.find((l) => l.code === code) ?? SUPPORTED_LANGUAGES[4];
}

export function getLanguageLabel(code: LanguageCode): string {
  if (code === 'auto') return 'Auto-detect';
  return getLanguageByCode(code).name;
}

/**
 * Lightweight Unicode script detection for auto-detecting uploaded PDF language.
 */
export function detectLanguageFromText(sample: string): LanguageCode {
  if (!sample || sample.trim().length < 8) return 'en';

  const counts: Record<string, number> = {
    bn: 0,
    hi: 0,
    gu: 0,
    pa: 0,
    or: 0,
    ta: 0,
    te: 0,
    kn: 0,
    ml: 0,
    ur: 0,
    mni: 0,
    sat: 0,
    en: 0,
  };

  let assameseSpecific = 0;
  let marathiSpecific = 0;

  for (const ch of sample) {
    const cp = ch.codePointAt(0);
    if (cp === undefined) continue;
    if (cp >= 0x0980 && cp <= 0x09ff) {
      counts.bn += 1;
      if (cp === 0x09f0 || cp === 0x09f1) assameseSpecific += 1;
    } else if (cp >= 0x0900 && cp <= 0x097f) {
      counts.hi += 1;
      if (cp === 0x0933 || cp === 0x0934) marathiSpecific += 1;
    } else if (cp >= 0x0a80 && cp <= 0x0aff) {
      counts.gu += 1;
    } else if (cp >= 0x0a00 && cp <= 0x0a7f) {
      counts.pa += 1;
    } else if (cp >= 0x0b00 && cp <= 0x0b7f) {
      counts.or += 1;
    } else if (cp >= 0x0b80 && cp <= 0x0bff) {
      counts.ta += 1;
    } else if (cp >= 0x0c00 && cp <= 0x0c7f) {
      counts.te += 1;
    } else if (cp >= 0x0c80 && cp <= 0x0cff) {
      counts.kn += 1;
    } else if (cp >= 0x0d00 && cp <= 0x0d7f) {
      counts.ml += 1;
    } else if ((cp >= 0x0600 && cp <= 0x06ff) || (cp >= 0x0750 && cp <= 0x077f)) {
      counts.ur += 1;
    } else if (cp >= 0xabc0 && cp <= 0xabff) {
      counts.mni += 1;
    } else if (cp >= 0x1c50 && cp <= 0x1c7f) {
      counts.sat += 1;
    } else if ((cp >= 0x41 && cp <= 0x5a) || (cp >= 0x61 && cp <= 0x7a)) {
      counts.en += 1;
    }
  }

  let best: LanguageCode = 'en';
  let maxCount = 0;
  for (const [code, value] of Object.entries(counts)) {
    if (value > maxCount) {
      maxCount = value;
      best = code as LanguageCode;
    }
  }

  if (best === 'bn' && assameseSpecific > 0) return 'as';
  if (best === 'hi' && marathiSpecific >= 2) return 'mr';
  return best;
}
