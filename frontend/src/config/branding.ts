// Centralized branding configuration.
//
// To change the logo later, edit ONLY this file:
//
// 1. Icon logo (default): set type to "icon" and pick any lucide-react icon name.
// 2. Image logo: drop your file into /public (e.g. public/logo.png) and set
//    type to "image" with value "/logo.png". If the image fails to load,
//    the app automatically falls back to the icon below.
//
// No other component needs to be touched.

export type LogoConfig =
  | { type: 'icon'; value: 'BrainCircuit' | 'Sparkles' | 'BarChart3' | 'Boxes' }
  | { type: 'image'; value: string; alt?: string }

export const branding = {
  appName: 'Explainable Retail Intelligence',
  tagline: 'AI-Powered Retail Analytics',
  logo: {
    type: 'icon',
    value: 'BrainCircuit',
  } as LogoConfig,
}
