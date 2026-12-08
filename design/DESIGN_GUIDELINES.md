# Formetry — Master Design Guidelines

## 1. Design philosophy

Design Formetry as a premium, science-driven fitness, nutrition and body recomposition platform that combines:

- Apple's minimalist design philosophy.
- The precision of scientific instruments.
- Modern AI and computational technology.
- Premium athletic aesthetics.
- Gender-neutral visual identity.

Formetry should feel like a sophisticated instrument for understanding and improving the human body, rather than a conventional fitness tracker.

Prioritize simplicity, functionality, visual harmony, precision and timelessness.

Avoid generic fitness aesthetics, aggressive bodybuilding imagery, excessive decoration and recognizable AI-generated interface patterns.

## 2. Brand identity

**Brand name:** Formetry

**Tagline:** Measure. Transform. Thrive.

**Core brand associations:**

- Precision
- Energy
- Science
- Intelligence
- Strength
- Health
- Transformation
- Progress
- Technology

The brand should feel premium but accessible, scientific but not clinical, athletic but not aggressive.

## 3. Logo

Use the latest approved Formetry logo assets provided in the project.

The logo consists of:

- Two abstract human silhouettes representing inclusivity.
- A large lightning bolt formed by negative space between the silhouettes, representing energy and transformation.
- Four rounded scanner brackets representing measurement, precision and technology.

The logo must remain recognizable at small sizes.

Never:

- Redraw or reinterpret the approved logo.
- Modify the negative space between silhouettes.
- Change the proportions or thickness of scanner brackets.
- Stretch or distort the logo.
- Add gradients, shadows or decorative effects.
- Substitute the logo with an emoji or generic icon.

Use existing SVG assets whenever possible.

Use white logos on dark surfaces and black logos on light surfaces.

## 4. Theme system

Support three appearance settings:

- System — default.
- Dark.
- Light.

Follow the operating system or browser color scheme when System is selected.

If system preferences cannot be determined, fall back to Dark.

Dark mode is the primary brand presentation and should be prioritized in promotional materials, product screenshots and design previews.

Both themes must receive equal attention to readability, contrast, visual hierarchy and accessibility.

Persist the user's explicit theme preference across sessions.

Apply theme preferences before the first page render to prevent flashing between themes.

Use semantic design tokens rather than hardcoded colors throughout components.

For web development, support `prefers-color-scheme`.

For iOS, respect native system appearance preferences.

## 5. Color palette

### Brand colors

- Absolute Black: `#000000`
- Pure White: `#FFFFFF`
- Electric Violet: `#6366FF`

Electric Violet is the primary accent color, representing intelligence, technology and energy.

Use it sparingly for primary actions, selected states, focus indicators, progress indicators and important interactive elements.

### Dark theme

- Background: `#000000`
- Surface: `#121212`
- Elevated surface: `#1C1C1E`
- Secondary surface: `#242426`
- Primary text: `#FFFFFF`
- Secondary text: `#A1A1AA`
- Border: `#2C2C2E`
- Accent: `#6366FF`

### Light theme

- Background: `#F5F5F7`
- Surface: `#FFFFFF`
- Secondary surface: `#F0F0F2`
- Primary text: `#000000`
- Secondary text: `#636366`
- Border: `#D1D1D6`
- Accent: `#6366FF`

### Functional colors

- Success: `#30D158`
- Warning: `#FFB340`
- Error: `#FF453A`
- Information: `#0A84FF`

Create accessible, theme-specific variants of accent and functional colors wherever necessary.

Do not assume that a brand color automatically meets accessibility contrast requirements.

### Color distribution

Aim approximately for:

- 85–90% monochromatic neutral colors.
- 5–10% accent colors.
- Up to 5% functional colors.

Avoid unnecessary gradients, neon effects, multicolored cards and decorative color combinations.

## 6. Typography

Use:

- Sora for the brand wordmark and selected marketing headlines.
- Inter for website interfaces, articles and general web content.
- Native SF Pro system typography for iOS.

Use tabular numerals for calories, measurements, percentages, exercise weights and scientific data.

### Typography hierarchy

| Element | Size | Weight |
|---|---|---|
| Marketing headline | 48–64 | 600–700 |
| Page title | 32–40 | 600 |
| Section heading | 24–28 | 600 |
| Card heading | 18–20 | 600 |
| Body text | 16–17 | 400 |
| Secondary text | 14 | 400 |
| Caption | 12–13 | 400–500 |
| Primary metric | 36–56 | 500–600 |

Use responsive typography where appropriate.

Avoid excessive boldness, uppercase text, decorative fonts and unnecessary letter spacing.

## 7. Spacing and layout

Use a 4-point spacing system with an 8-point primary rhythm.

Standard spacing tokens:

`4, 8, 12, 16, 24, 32, 48, 64, 96`

Use generous negative space and consistent alignment.

Every interface element must have a clear purpose.

Prefer visual hierarchy through typography, spacing and contrast rather than borders and decoration.

Use responsive, mobile-first layouts.

Avoid placing every piece of content inside a separate card.

## 8. Geometry

Use soft, deliberate corner radii inspired by the rounded scanner brackets of the Formetry logo.

Standard radius tokens:

- Small elements: 8
- Controls and buttons: 12
- Cards: 20
- Large containers: 28
- Circular elements: full radius

Avoid excessive rounding, inconsistent radii and making every button or container pill-shaped.

Use subtle borders and surface contrast instead of heavy shadows.

## 9. Iconography

Use:

- Lucide icons for web interfaces.
- SF Symbols for native iOS interfaces.

Icons should be minimal, rounded and visually consistent.

Standard icon size: 24 px or pt.

Standard custom web icon stroke: approximately 1.75–2 px.

Do not use emojis as interface icons.

Prefer recognizable icons with clear labels when their meaning is not obvious.

## 10. UI components

Create reusable, accessible components for:

- Buttons
- Inputs
- Selectors
- Toggles
- Navigation
- Tabs
- Cards
- Dialogs
- Bottom sheets
- Progress indicators
- Charts
- Metric displays
- Tables
- Search
- Notifications
- Loading states
- Empty states
- Error states
- Article previews

Each component must support relevant default, hover, pressed, focused, selected, disabled, loading and error states.

Prefer one dominant action per screen.

Use accent colors intentionally rather than making every interactive element violet.

Avoid unnecessary glassmorphism, oversized cards, excessive shadows and decorative animations.

## 11. Data visualization

Data visualization is a central part of the Formetry identity.

Design charts to resemble precise scientific instruments while remaining understandable to ordinary users.

Requirements:

- Always display measurement units.
- Use readable numerical labels.
- Clearly distinguish measured, calculated, estimated and predicted values.
- Display uncertainty ranges when appropriate.
- Avoid misleading chart scales.
- Use consistent colors for the same metrics.
- Never communicate meaning through color alone.
- Provide accessible alternatives to charts.
- Avoid unnecessary numerical precision.

Do not automatically classify weight loss or weight gain as positive or negative. Interpret changes according to the user's individual goals.

Prioritize clarity over visual spectacle.

## 12. Website and scientific articles

The Formetry website should combine the aesthetics of a premium technology company with the readability and credibility of a scientific publication.

Article pages should include, where relevant:

- Clear article titles.
- Concise summaries.
- Readable typography.
- Author and reviewer information.
- Publication and update dates.
- Scientific references.
- Research limitations.
- Relevant charts and illustrations.
- Related articles.
- Contextual calls to action.

Use a comfortable reading width of approximately 65–75 characters per line.

Maintain consistent design across the landing page, article pages, calculators, interactive tools and future services.

Design article templates to accommodate manually published content and content generated through Formetry's future content factory.

Use semantic HTML and ensure that essential article content remains accessible without client-side JavaScript.

Do not sacrifice usability, performance or search engine accessibility for decorative effects.

## 13. Photography and illustrations

Use authentic, premium and scientifically credible imagery.

Preferred subjects:

- Athletic movement.
- Strength training.
- Human anatomy.
- Nutrition and real food.
- Scientific research.
- Body measurements.
- Mathematical and computational visualizations.

Represent different genders, body types and fitness levels.

Avoid unrealistic physiques, sexualized imagery, aggressive gym aesthetics, generic AI robots and misleading before-and-after comparisons.

Prefer monochromatic imagery when appropriate, but preserve natural colors when they communicate useful information.

## 14. Motion design

Motion should feel natural, responsive and understated.

Recommended durations:

- Button feedback: 100–150 ms.
- Toggle transitions: 150–200 ms.
- Component transitions: 200–300 ms.
- Page transitions: 250–350 ms.
- Chart animations: 400–600 ms.

Respect system Reduce Motion preferences.

Use native haptic feedback on iOS where appropriate.

Never allow animation to delay essential interactions.

## 15. Accessibility

Target WCAG 2.2 AA for web interfaces and follow native accessibility conventions on iOS.

Requirements:

- Accessible text contrast.
- Visible keyboard focus.
- Keyboard navigation.
- Screen reader support.
- Semantic HTML.
- Dynamic Type support on iOS.
- Reduced motion support.
- Minimum 44 × 44 pt touch targets on iOS.
- Appropriate touch targets on mobile web.
- No reliance on color alone.
- Support for text enlargement.

Accessibility is a core design requirement, not an optional enhancement.

## 16. Brand voice

Communicate like an intelligent, evidence-based personal coach.

Use language that is:

- Clear.
- Concise.
- Confident.
- Scientific.
- Supportive.
- Nonjudgmental.
- Honest about uncertainty.

Avoid exaggerated promises, pseudoscience, shame-based motivation and unsupported health claims.

Prefer measurable outcomes and practical explanations.

## 17. Technical implementation

Maintain a single source of truth for design tokens.

For the website:

- Use CSS custom properties for semantic design tokens.
- Centralize typography, colors, spacing, radii and component styles.
- Use reusable templates and components.
- Keep JavaScript minimal.
- Preserve compatibility with Flask, Jinja and HTMX.
- Avoid unnecessary frontend frameworks and dependencies.

For iOS:

- Prefer native SwiftUI components.
- Respect system conventions.
- Use semantic colors and shared design tokens.
- Support native accessibility and appearance settings.

Keep branding consistent across platforms without forcing identical layouts or overriding useful native conventions.

## 18. Design documentation

Maintain the following structure:

```text
design/
├── DESIGN_GUIDELINES.md
├── tokens.json
├── assets/
│   ├── logo/
│   ├── website/
│   ├── ios/
│   └── social/
└── references/
```

Treat the approved logo assets and design guidelines as authoritative.

Do not independently redesign the brand while implementing individual features.

If a new component requires a design decision not covered by these guidelines, choose the simplest consistent solution and document the decision.

## 19. Final design review

Before completing any implementation, verify:

- Consistency with Formetry's brand identity.
- Correct use of approved logo assets.
- System theme as the default appearance.
- Dark and light mode compatibility.
- Responsive behavior.
- Accessibility.
- Typography and spacing consistency.
- Scientific data readability.
- Performance.
- Absence of unnecessary visual decoration.

The final product should feel like a premium, carefully engineered, science-driven platform.

Every design decision should contribute to precision, clarity, usability or brand recognition.