import type { AppearanceSettings } from "./types";

const forestSvg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800"><rect width="1200" height="800" fill="#dcebd8"/><path d="M0 590 Q240 500 450 590 T900 570 T1400 590 V800 H0Z" fill="#aacba6"/><g fill="none" stroke="#47794f" stroke-width="17" opacity=".72"><path d="M110 0v680M340 0v620M580 0v700M820 0v610M1050 0v690"/></g><g fill="#5c9a62" opacity=".8"><path d="M112 120q-110-95-155-35 65 8 155 35Zm0 0q95-110 165-61-70 14-165 61Zm228 105q-105-90-160-30 68 6 160 30Zm0 0q100-105 167-54-69 11-167 54Zm240-110q-110-95-160-35 66 9 160 35Zm0 0q100-108 170-55-72 12-170 55Zm240 190q-110-96-165-35 70 9 165 35Zm0 0q100-110 170-58-72 14-170 58Zm230-150q-110-90-163-28 68 6 163 28Zm0 0q98-106 168-55-69 13-168 55Z"/></g></svg>`;
const forestBackground = `linear-gradient(rgb(246 251 242 / 42%), rgb(240 248 236 / 64%)), url("data:image/svg+xml,${encodeURIComponent(forestSvg)}")`;

export function applyAppearance(settings: AppearanceSettings) {
  const body = document.body;
  const backgrounds: Record<AppearanceSettings["background_preset"], string> = {
    "bamboo-gradient": "radial-gradient(ellipse at 12% 15%, rgb(125 190 132 / 28%), transparent 34%), linear-gradient(135deg, #e9f5e7, #d7ebd5 52%, #f2f7e8)",
    "bamboo-forest": forestBackground,
    night: "radial-gradient(ellipse at 78% 10%, rgb(53 102 84 / 42%), transparent 38%), linear-gradient(145deg, #15251f, #1d3429 48%, #101a1b)",
    custom: settings.background_url
      ? `linear-gradient(rgb(13 24 16 / 36%), rgb(13 24 16 / 36%)), url("${settings.background_url.replace(/["\\]/g, "")}")`
      : "linear-gradient(135deg, #e9f5e7, #d7ebd5 52%, #f2f7e8)",
  };
  body.style.backgroundImage = backgrounds[settings.background_preset] ?? backgrounds["bamboo-gradient"];
  body.style.backgroundAttachment = "fixed";
  body.style.backgroundPosition = "center";
  body.style.backgroundSize = "cover";
  body.style.backgroundColor = settings.background_preset === "night" ? "#101a1b" : "#eef5ee";
}

export function notifyAppearanceChanged() {
  window.dispatchEvent(new Event("pandacode-settings-updated"));
}
