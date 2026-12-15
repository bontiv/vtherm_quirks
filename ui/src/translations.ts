import { defineTranslations } from "@vtherm/dashboard-sdk";
import type { PartialCatalog } from "@vtherm/dashboard-sdk";

// The English catalog gives the keys. French and German can be partial: a missing key is shown in English.
const en = {
  "plugin.title": "Quirks",
} as const;

const fr = {
  "plugin.title": "Quirks",
} satisfies PartialCatalog<typeof en>;

const de = {
  "plugin.title": "Quirks",
} satisfies PartialCatalog<typeof en>;

export const translations = defineTranslations(en, { fr, de });
export const { t } = translations;