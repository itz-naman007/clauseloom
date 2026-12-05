import en from '../i18n/en.json';
import hi from '../i18n/hi.json';

export type Dict = typeof en;
export type Lang = 'en' | 'hi';
export type SampleKind = 'rental' | 'freelance';

export const dictionaries: Record<Lang, Dict> = { en, hi };
