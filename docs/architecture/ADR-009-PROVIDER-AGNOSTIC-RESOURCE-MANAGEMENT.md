# ADR-009: Provider-Agnostic architecture and Invisible Intelligence Management

**Status:** proposed with KARUSU-PROFESSIONAL-FOUNDATION-001; direction decided by the owner
on 2026-12-01. Nothing here is implemented beyond what [Architecture](ARCHITECTURE.md) lists.

## Context

Work stops when one commercial provider's quota runs out, and people manage context,
sessions, tokens and provider commands by hand. The existing code already has a vendor-neutral
provider contract, one dispatch path, recorded run facts, and a confirmation bound to the
provider's identity.

## Decision

1. **Provider-Agnostic.** Vendor names and behaviour stay inside an adapter and the
   composition point. Domain records hold no provider session as the source of engineering
   context.
2. **Two roles.** Agents that build KARUSU and providers KARUSU orchestrates are qualified
   separately, per exact version and use. Qualification never transfers.
3. **Invisible Intelligence Management.** KARUSU, not the person, will manage context,
   session renewal, handoffs, usage and quota, so the visible conversation is independent of
   provider sessions. It is invisible in effort, **not in authority**: what is sent, to whom
   and what it may cost stay disclosed and consented.
4. **No new subsystem** until a need is demonstrated. Extend the provider contract, recorded
   run facts and dispatch.
5. **Honest telemetry.** A value a provider does not expose is UNKNOWN. Estimates are
   labelled. Paid usage is never enabled automatically.
6. **Fallback** goes only to a provider the person authorized beforehand, with its own
   disclosure.
7. Only native command-line interfaces and their own sign-in: no API keys or direct
   commercial APIs.

## Consequences

- Requests are stateless today; continuity and session renewal need new recorded data and a
  later migration (backlog B-46, B-61).
- Usage records are incomplete (B-54), and native quota signals may not exist (B-62).
- Minimum sufficient resource management is a Milestone A criterion; optimization and routing
  are deferred ([roadmap](../ROADMAP.md#invisible-intelligence-management)).
- The Codex adapter comes before write execution, testing the contract with a second vendor.

## Not decided

Data model, storage, session policy, quota sources and fallback consent design.
