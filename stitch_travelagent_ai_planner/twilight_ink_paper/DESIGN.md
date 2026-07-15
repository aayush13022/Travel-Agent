---
name: Twilight Ink & Paper
colors:
  surface: '#faf9f6'
  surface-dim: '#dbdad7'
  surface-bright: '#faf9f6'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f4f3f1'
  surface-container: '#efeeeb'
  surface-container-high: '#e9e8e5'
  surface-container-highest: '#e3e2e0'
  on-surface: '#1a1c1a'
  on-surface-variant: '#46464c'
  inverse-surface: '#2f312f'
  inverse-on-surface: '#f2f1ee'
  outline: '#77767d'
  outline-variant: '#c7c6cd'
  surface-tint: '#5a5d70'
  primary: '#030513'
  on-primary: '#ffffff'
  primary-container: '#1a1e2e'
  on-primary-container: '#828599'
  inverse-primary: '#c2c5db'
  secondary: '#775a19'
  on-secondary: '#ffffff'
  secondary-container: '#fed488'
  on-secondary-container: '#785a1a'
  tertiary: '#050606'
  on-tertiary: '#ffffff'
  tertiary-container: '#1d1f1f'
  on-tertiary-container: '#858687'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#dee1f8'
  primary-fixed-dim: '#c2c5db'
  on-primary-fixed: '#171b2b'
  on-primary-fixed-variant: '#424658'
  secondary-fixed: '#ffdea5'
  secondary-fixed-dim: '#e9c176'
  on-secondary-fixed: '#261900'
  on-secondary-fixed-variant: '#5d4201'
  tertiary-fixed: '#e2e2e2'
  tertiary-fixed-dim: '#c6c6c7'
  on-tertiary-fixed: '#1a1c1c'
  on-tertiary-fixed-variant: '#454747'
  background: '#faf9f6'
  on-background: '#1a1c1a'
  surface-variant: '#e3e2e0'
typography:
  display-lg:
    fontFamily: Playfair Display
    fontSize: 56px
    fontWeight: '700'
    lineHeight: 64px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Playfair Display
    fontSize: 40px
    fontWeight: '700'
    lineHeight: 48px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Playfair Display
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
  headline-sm:
    fontFamily: Playfair Display
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  body-lg:
    fontFamily: Hanken Grotesk
    fontSize: 18px
    fontWeight: '400'
    lineHeight: 28px
  body-md:
    fontFamily: Hanken Grotesk
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  label-caps:
    fontFamily: Hanken Grotesk
    fontSize: 12px
    fontWeight: '600'
    lineHeight: 16px
    letterSpacing: 0.1em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  unit: 8px
  container-max: 1280px
  gutter: 24px
  margin-mobile: 20px
  margin-desktop: 64px
---

## Brand & Style
The design system is built upon the "Japan at dusk" narrative—a moment of transition characterized by stillness, precision, and deep, atmospheric tones. It targets a sophisticated traveler who values curation over clutter and editorial depth over algorithmic noise.

The style is **Modern Editorial**. It rejects common AI tropes in favor of a "physical paper" feel. The interface utilizes full-bleed photography, generous margins, and a structured layout that feels like a high-end travel monograph. The emotional response is one of calm, focused intention, evoking the feeling of planning a journey in a quiet library as the sun sets.

## Colors
The palette is rooted in the traditional pigments of Japanese landscapes at twilight. 

- **Primary (Indigo Ink):** Used for typography, primary iconography, and structural high-contrast elements. It represents the deepening sky.
- **Secondary (Muted Gold):** Used sparingly for interactive cues, success states, or premium highlights. It mimics the last glint of sunlight on temple roofs.
- **Surface (Soft Paper):** The primary background color. It provides a warm, tactile base that reduces eye strain compared to pure white.
- **Stone Grey:** Used for secondary surfaces, borders, and disabled states, providing a subtle contrast against the paper background.
- **Shadow (Deep Temple):** A near-black indigo used for depth and layering, avoiding neutral blacks to maintain the color temperature.

## Typography
The typography system relies on the contrast between the expressive, high-contrast strokes of **Playfair Display** and the functional, clean precision of **Hanken Grotesk**.

Headlines should be treated as editorial elements—often centered or purposefully offset to create a sense of rhythm. Large display sizes are reserved for destination names and section headers. Body text maintains a generous line height to ensure legibility during long-form itinerary reading. Labels and metadata use uppercase Hanken Grotesk with increased tracking to evoke the feeling of a catalog or index.

## Layout & Spacing
The layout follows a **Fluid Grid** model with an emphasis on "negative space as a luxury." 

On desktop, the design system utilizes a 12-column grid with wide margins (64px) to center the focus on content. On mobile, the grid collapses to 4 columns with 20px margins. 

Spacing between sections should be aggressive—favoring more whitespace to allow destination photography to "breathe." Content blocks are grouped logically with tighter internal spacing (using the 8px unit) but separated by large vertical gaps to prevent the UI from feeling crowded or "app-like."

## Elevation & Depth
This design system avoids traditional drop shadows in favor of **Tonal Layers** and **Subtle Textures**.

- **Level 0 (Base):** Soft Paper (#FAF9F6).
- **Level 1 (Cards/Panels):** Stone Grey (#F2F2F2) with a 1px solid border in Indigo Ink at 10% opacity. 
- **Level 2 (Modals/Overlays):** Soft Paper surfaces with a "Deep Temple" shadow—very low opacity (8%), large blur (32px), and no offset, creating a soft atmospheric glow rather than a hard lift.

Photography should occasionally utilize a subtle grain texture overlay to reinforce the printed editorial aesthetic.

## Shapes
Shapes are **Soft (0.25rem)**. This design system avoids hyper-rounded "pill" shapes or aggressive "bento box" curves. The slight rounding provides a hint of modern approachability while maintaining the structural integrity of a formal grid. 

Buttons and input fields should feel like precise architectural elements. Interactive components use the base 4px radius, while large image containers may use 8px (rounded-lg) to soften the impact of full-bleed photography.

## Components
- **Buttons:** Primary buttons are solid Indigo Ink with Muted Gold text or white text. They are rectangular with a 4px radius. No gradients.
- **Itinerary Cards:** Use Stone Grey backgrounds. Typography is the hero here—destination names in Playfair Display SM, with time/duration labels in Hanken Grotesk Caps.
- **Input Fields:** Minimalist design—bottom-only borders or very light Stone Grey enclosures. Focus states use a 1px Indigo Ink border.
- **Photography Containers:** Always include a subtle inner vignette or "dusk" gradient overlay (Indigo to Transparent) to ensure white text remains legible over images.
- **Navigation:** A clean, top-aligned bar with text-only links. Avoid heavy icons; use thin-stroke (1px) linear icons only when necessary for functional clarity.
- **Selection Chips:** Instead of pills, use small rectangular tags with a light Indigo tint background and sharp corners or minimal 2px radius.