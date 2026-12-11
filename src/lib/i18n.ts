import en from '@/locales/en.json'
import hi from '@/locales/hi.json'
import pa from '@/locales/pa.json'
import gu from '@/locales/gu.json'
import mr from '@/locales/mr.json'
import bn from '@/locales/bn.json'
import kn from '@/locales/kn.json'
import te from '@/locales/te.json'

const locales: Record<string, Record<string, string>> = { en, hi, pa, gu, mr, bn, kn, te }

// Every language we actually have a file for. The picker and the stored
// preference are both checked against this, so an offer without a file
// can never reach the user again.
export const SUPPORTED_LANGUAGES = Object.keys(locales)

// Display metadata for the language picker. Filtered against the locale
// files above, so the picker can never offer a language we cannot render.
export interface LanguageOption {
  code: string
  name: string
  english: string
  flag: string
}

export const LANGUAGES: LanguageOption[] = [
  { code: 'hi', name: 'हिंदी', english: 'Hindi', flag: '🇮🇳' },
  { code: 'mr', name: 'मराठी', english: 'Marathi', flag: '🇮🇳' },
  { code: 'pa', name: 'ਪੰਜਾਬੀ', english: 'Punjabi', flag: '🇮🇳' },
  { code: 'gu', name: 'ગુજરાતી', english: 'Gujarati', flag: '🇮🇳' },
  { code: 'kn', name: 'ಕನ್ನಡ', english: 'Kannada', flag: '🇮🇳' },
  { code: 'te', name: 'తెలుగు', english: 'Telugu', flag: '🇮🇳' },
  { code: 'bn', name: 'বাংলা', english: 'Bengali', flag: '🇮🇳' },
  { code: 'en', name: 'English', english: 'English', flag: '🇬🇧' },
]

export const AVAILABLE_LANGUAGES = LANGUAGES.filter((lang) =>
  SUPPORTED_LANGUAGES.includes(lang.code)
)

// Human-readable name for a stored language code, e.g. 'kn' -> 'Kannada'.
export function languageName(code: string): string {
  return LANGUAGES.find((lang) => lang.code === code)?.english ?? code
}

// Stored crop values are English names ('Wheat'), optionally with a trailing
// emoji ('Wheat 🌾'). Map them to the translated label and keep the emoji.
const CROP_KEYS: Record<string, string> = {
  Wheat: 'crop.wheat',
  Rice: 'crop.rice',
  Cotton: 'crop.cotton',
  Soybean: 'crop.soybean',
  Maize: 'crop.maize',
  Sugarcane: 'crop.sugarcane',
  Tomato: 'crop.tomato',
  Onion: 'crop.onion',
  Potato: 'crop.potato',
  Pulses: 'crop.pulses',
}

const EMOJI_TAIL =
  /\s+[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}][\u{FE0F}\u{200D}\u{1F000}-\u{1FAFF}]*$/u

export function cropLabel(t: (key: string) => string, crop: string): string {
  const name = crop.replace(EMOJI_TAIL, '').trim()
  const emoji = crop.slice(name.length).trim()
  const label = t(CROP_KEYS[name] ?? name)
  return emoji ? `${label} ${emoji}` : label
}

export function getTranslation(key: string, lang: string): string {
  const dict = locales[lang] ?? locales.en
  return dict[key] ?? locales.en[key] ?? key
}

export type TranslationKey = keyof typeof en
