# repair112 — correct111 regex compile failure

111guarded executor tests exit2 beforecollection: namedgroupcontext definedtwice. Actualsource stilluses6characters andunderscoremiddle; claimedsummary wrong. No deploy. DeepSeekhelperONLY, Codexverification, Geminireview. All gatesOPEN.

Exact minimal repairs in current helper:
1. Delete _FUNC_TAIL_RE/_FUNC_BAD_RE/_FUNC_TERM_RE aliases and _FUNC_CONTEXT_RE declaration. In verify_functional_subject replace3aliasreferences directly with _COMPARE equivalents (TERMusedtwice). Nochangeexistingcomparison.
2. _FUNC_SUBJECT_RE must be `re.compile(r"[^\W_]+(?:-[^\W_]+)*(?:\s+[^\W_]+(?:-[^\W_]+)*){0,7}", re.UNICODE)`. Use fullmatch and explicit len(subject)<=40, preserveexactsubject, no underscore.
3. Replace two `dùng trong` alternatives with SINGLE group:
`r"|dùng\s+trong\s+(?P<context>[^\W_]+(?:\s+[^\W_]+){0,5})\s+(?:như\s+thế\s+nào|ra\s+sao)"`
There must be exactly ONE namedcontextgroup, bounded1–6WORDS. No separate contextregexvalidationneeded; keep _FUNC_SUBJECT_BAD_RE.search(context) only. Preserve AIallowed and secondpunctuationtrim.
4. Allothercodeunchanged. Runfocusedargv. No testoraclechanges, nohelperalternateexecutor. Fullsuite/physical only aftercompile+testsPASS.
