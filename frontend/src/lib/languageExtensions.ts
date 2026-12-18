import { cpp } from "@codemirror/lang-cpp";
import { python } from "@codemirror/lang-python";
import { java } from "@codemirror/lang-java";
import { StreamLanguage } from "@codemirror/language";
import { c, csharp } from "@codemirror/legacy-modes/mode/clike";
import type { Language } from "./types";

import { completeFromList } from "@codemirror/autocomplete";
import { EditorState } from "@codemirror/state";

function suggestions(words: string) {
  const autocomplete = completeFromList(words.split(" ").map(label => ({ label, type: "keyword" })));
  return EditorState.languageData.of(() => [{ autocomplete }]);
}

export const extensions = {
  c: [StreamLanguage.define(c), suggestions("printf scanf malloc free sizeof struct char int double return while for")],
  csharp: [StreamLanguage.define(csharp), suggestions("Console WriteLine ReadLine string int static public class foreach return")],
  cpp17: [cpp(), suggestions("cin cout vector sort lower_bound upper_bound push_back unordered_map priority_queue pair string")],
  python3: [python(), suggestions("input print range enumerate sorted reversed zip list tuple set dict map")],
  java: [java(), suggestions("Scanner System ArrayList HashMap Arrays Collections println nextInt StringBuilder")],
} satisfies Record<Language, unknown[]>;
