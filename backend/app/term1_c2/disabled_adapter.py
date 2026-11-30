"""Non-dispatching A1 adapter; no artifact, database, or network dependencies.

Not yet wired into S1: SAFE_SCOPE already records unavailable directly and its
accepted contract explicitly forbids adapter dispatch. No activation switch or
provider fallback is implemented.
"""


class AiNotAuthorized(RuntimeError):
    """AI dispatch is disabled; callers must preserve the unavailable outcome."""

    def __init__(self):
        super().__init__('real_ai_not_authorized')


class DisabledAiAdapter:
    def infer(self, *args, **kwargs):
        # Do not inspect payloads, operator settings or private artifacts.
        raise AiNotAuthorized()
