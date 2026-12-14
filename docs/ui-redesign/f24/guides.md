# F24: guides for a polished UI and UX

The owner wants the app to look polished (UI) and feel polished (UX), and asked on 2026-12-14 that F24 apply these guides. This page lists them and says which step of [plan-f24-ux-overhaul.md](../../plan-f24-ux-overhaul.md) uses each one. The checkable rules drawn from them live in the polish bar in [polish.md](polish.md).

Read a guide before the step that names it. Each step's PR says which rules from the guide it applied and which it skipped, with a reason.

## UI: how it looks

| Guide | Link | Used in | What to take |
|---|---|---|---|
| Refactoring UI (Wathan, Schoger) | refactoringui.com | D3, B3 | Spacing and type scales, colour with shade ramps, depth, removing visual noise, hierarchy by weight and colour before size |
| 7 Practical Tips for Cheating at Design (Schoger) | Medium | D3 | The short form of Refactoring UI |
| Practical Typography (Butterick) | practicaltypography.com | D3 | Type sizes, line length, weights |
| Radix Colors, "Understanding the scale" | radix-ui.com/colors | D3, B1 | A 12-step ramp per hue and which step serves background, border, text and accent; how light and dark themes pair |
| Material Design 3, colour roles and design tokens | m3.material.io | B1 | The base, semantic and component token tiers. Take the structure, not the look |
| Apple Human Interface Guidelines | developer.apple.com/design | D3, B2 | Desktop conventions for sidebars, toolbars and inspectors |

## UX: how it feels

| Guide | Link | Used in | What to take |
|---|---|---|---|
| Invisible Details of Interaction Design (Freiberg) | rauno.me | D3, B2, B3 | Response, hit targets, continuity of motion, the details that make a control feel right |
| Web Interface Guidelines (Vercel) | vercel.com/design/guidelines | B2, B3 | A checklist for keyboard, focus, forms, loading, optimistic updates and motion. Every build PR runs it |
| Emil Kowalski, blog and Animations on the Web | emilkowal.ski | D3, B3 | Durations, easing, when not to animate |
| NN/g, Response Times: The 3 Important Limits | nngroup.com | D1, B2 | 0.1 s feels instant, 1 s keeps the flow. Backs the latency targets in [jobs.md](jobs.md) |
| NN/g, 10 Usability Heuristics | nngroup.com | D3, B3 | Status, undo, error prevention and recovery, recognition over recall |
| Laws of UX (Yablonski) | lawsofux.com | D3 | Fitts's and Hick's laws for target size and choice count |
| About Face (Cooper and others) | book | D3, B2 | Desktop apps for expert users who return daily: editing, undo, no needless confirmations |
| Don't Make Me Think (Krug) | book | D3 | Clarity of navigation and labels |
| The Design of Everyday Things (Norman) | book | D3 | Signifiers and feedback |
| Designing Interfaces (Tidwell) | book | D3 | Patterns: master-detail, inspector, command palette |
| Inclusive Components (Pickering) | inclusive-components.design | B2, B3 | Accessible components; keyboard and screen reader behaviour |

## By step

- **D3, layout prototypes (first half):** Laws of UX, NN/g heuristics, About Face, Don't Make Me Think, Designing Interfaces, Apple HIG and Rauno's essay. Each prototype notes which of these it follows.
- **D3, style and themes (second half):** Refactoring UI, Practical Typography, Radix Colors and Emil Kowalski. `style.md` states how each scale and token follows them, and meets the polish bar.
- **B1, tokens and themes:** Radix Colors and Material Design 3's token tiers.
- **B2 and B3, the rebuild:** each PR runs the Vercel Web Interface Guidelines and the polish bar over the regions it changes, and lists any item it fails with the reason. Inclusive Components for each new control. B3 also checks the NN/g heuristics for status and error recovery.
- **B3, the new style:** Refactoring UI and the full polish bar, every theme in light and dark.
