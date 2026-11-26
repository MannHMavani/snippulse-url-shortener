---
trigger: always_on
---

# 🎨 Ax-Stitch Frontend (hub-api) Architecture & Code Structure Guidelines

**Description:**
Mandatory architectural guidelines, design patterns, and project structure rules derived from the **Ax-Stitch** frontend (`hub-api`). All frontend code developed in this project must strictly mirror and preserve the conventions, directory hierarchy, and layer isolation established in `ax-stitch/hub-api`.

---

## 📁 1. Project Directory Structure

The frontend is a **Next.js 14 App Router** application written in TypeScript (Strict Mode) using MUI v5 and Tailwind CSS. All source code lives under `src/`:

```text
hub-api/
├── middleware.ts                # Next.js edge middleware (JWT verification, route gating, security headers)
├── next.config.mjs              # Next.js build and environment configuration
├── tailwind.config.ts           # Tailwind CSS configuration with logical properties
├── tsconfig.json                # TypeScript paths & compiler options
├── package.json                 # Dependencies (React 18, Next 14, MUI v5, TanStack Query, Recoil)
│
└── src/
    ├── app/                     # Next.js 14 App Router (pages and layouts only)
    │   ├── layout.tsx           # Root HTML layout with global providers
    │   ├── (blank-layout-pages) # Unauthenticated routes (login, forgot-password, sso, maintenance)
    │   │   ├── layout.tsx       # BlankLayout wrapper
    │   │   └── <auth-flow>/page.tsx
    │   ├── (dashboard)/         # Authenticated dashboard routes
    │   │   ├── layout.tsx       # RouteGuard + Providers + VerticalLayout wrapper
    │   │   └── <feature>/page.tsx # Lean page wrappers (metadata + feature component)
    │   └── api/                 # Next.js edge route handlers (e.g., maintenance-status)
    │
    ├── @core/                   # Core theme engine, base components, style presets
    │   ├── components/          # Low-level core components (scroll-to-top, custom inputs)
    │   ├── hooks/               # Core framework hooks (settings, media queries)
    │   ├── styles/              # Global styled components and Emotion setups
    │   └── theme/               # MUI theme palettes, overrides, typography, shadows
    │
    ├── @layouts/                # Structural layout templates
    │   ├── BlankLayout.tsx      # Full-page layout for auth/standalone pages
    │   ├── VerticalLayout.tsx   # Sidebar + Navbar + Content + Footer admin layout
    │   └── LayoutWrapper.tsx    # Dynamic layout switcher
    │
    ├── @menu/                   # Domain Feature UI & Navigation
    │   └── components/          # FEATURE MODULES (e.g., feedManage, insights, chat, settlement-configurations)
    │       └── <feature>/       # Mini DDD feature modules
    │           ├── components/  # Feature UI subcomponents, tables, modals, filters
    │           ├── hooks/       # Feature-specific state and custom hooks
    │           ├── api/         # (Optional) Feature-specific API endpoints
    │           └── types/       # (Optional) Feature-specific TypeScript interfaces
    │
    ├── api/                     # Central Axios client and network infrastructure
    │   └── api.ts               # Unified apiRequest, token refresh rotation, 5xx error masking
    │
    ├── api-actions/             # Centralized API service actions
    │   └── <feature>Actions.ts  # Exported async functions for backend REST endpoints
    │
    ├── components/              # Shared application-wide UI components
    │   ├── layout/              # Navigation, Navbar, Footer implementations
    │   ├── Providers.tsx        # Composed providers (MUI Theme, QueryClient, Recoil)
    │   ├── MaintenanceGuard.tsx # Scheduled maintenance blocking overlay
    │   └── ChatWidget.tsx       # Embeddable assistant widget integration
    │
    ├── configs/                 # Static configuration singletons
    │   ├── themeConfig.ts       # Layout mode, skin, navbar type, theme settings
    │   ├── maintenanceConfig.ts # Maintenance window schedules
    │   └── primaryColorConfig.ts
    │
    ├── context/                 # React Context Providers
    │   ├── AuthContext.tsx      # User authentication state, login/logout, tokens
    │   ├── FilterContext.tsx    # Global dashboard filter state
    │   └── DateRangeContext.tsx # Unified date-range picker state
    │
    ├── guard/                   # Route protection and authorization guards
    │   ├── route-guard.tsx      # Client-side RouteGuard (auth validation & redirects)
    │   └── ViewOnlyGuard.tsx    # Role-based read-only permission disabling
    │
    ├── hooks/                   # Shared custom React hooks
    │   ├── useAuth.ts           # Access auth context
    │   ├── useDebounce.ts       # Debounce utility hook for inputs/search
    │   └── usePageTracking.ts  # Analytics view tracking
    │
    ├── types/                   # Shared TypeScript interfaces & types
    │   └── <domain>Types.ts     # Domain payloads, response models, enum mappings
    │
    ├── utils/                   # Shared stateless utilities
    │   ├── tokenactions.ts      # Cookie/LocalStorage JWT helpers (get, set, remove)
    │   ├── maintenance.ts       # Client/server maintenance calculation
    │   ├── cryptoUrlUtils.ts    # URL encryption / hash state serialization
    │   └── utils.ts             # String helpers, formatters, date utilities
    │
    └── views/                   # Full-page view presentations (e.g., LoginV2, ResetPassword)
```

---

## 📐 2. Core Architectural Invariants

### A. Lean Page Principle (`src/app/(dashboard)/**/page.tsx`)
* **Never write business logic, state, or complex JSX in `page.tsx`.**
* Pages in `src/app/` are lightweight Server Component wrappers responsible only for:
  1. Defining `metadata` (`title`, `description`).
  2. Importing and rendering the root feature component from `@/@menu/components/<feature>/`.
* **Standard Page Pattern:**
  ```tsx
  import React from 'react'
  import ManualSegmentList from '@/@menu/components/manual-segment/ManualSegmentList'

  export const metadata = {
    title: 'Manual Segment',
    description: 'Manage manual segments for your websites.'
  }

  const ManualSegmentPage = () => {
    return <ManualSegmentList />
  }

  export default ManualSegmentPage
  ```

### B. Path Aliases & Import Hierarchy
* **Always use TypeScript path aliases**; avoid deep relative imports (`../../../`):
  * `@/*` → `./src/*`
  * `@core/*` → `./src/@core/*`
  * `@layouts/*` → `./src/@layouts/*`
  * `@menu/*` → `./src/@menu/*`
  * `@components/*` → `./src/components/*`
  * `@configs/*` → `./src/configs/*`
  * `@views/*` → `./src/views/*`
* **Consistent Type Imports:** Always use `import type { ... }` when importing types to optimize tree-shaking:
  ```tsx
  import type { ChildrenType } from '@core/types'
  import type { AxiosResponse } from 'axios'
  ```
* **Strict Import Ordering:**
  1. `react` and React hooks
  2. `next/**` imports
  3. External libraries (`@mui/**`, `axios`, `date-fns`, etc.)
  4. Internal aliases (`@/*`, `@core/*`, `@menu/*`, `@components/*`)
  5. Local/relative styles or assets

### C. API & Network Layer Isolation
* **Zero Direct `fetch()` or Unwrapped `axios` in Components:**
  * All HTTP communication must go through `src/api/api.ts` or `src/api-actions/<feature>Actions.ts`.
* **API Action Pattern (`src/api-actions/<feature>Actions.ts`):**
  ```ts
  import api from '@/api/api'

  export const getChatConfig = async (id: string = '1', version?: number) => {
    try {
      const url = version != null ? `/chat/config/info/${id}?version=${version}` : `/chat/config/info/${id}`
      const response = await api.get(url)
      if (response.status !== 200) {
        throw new Error(response.data?.message || 'Failed to fetch configuration')
      }
      return response.data?.data
    } catch (error) {
      console.error('Error in getChatConfig:', error)
      throw error
    }
  }
  ```
* **Security & Error Masking:**
  * Raw 5xx backend errors must never be surfaced verbatim to the user (they leak database column names and internal IPs). `api.ts` automatically masks them to safe generic messages.
* **Token Management:**
  * Use `@/utils/tokenactions` (`getToken`, `setToken`, `removeToken`) to maintain JWT tokens in secure cookies and synchronize state with `AuthContext`.

### D. Feature Domain Organization (`src/@menu/components/<feature>/`)
* For modular features, co-locate related components, hooks, and types inside `@menu/components/<feature>/`:
  * `components/`: UI pieces (modals, forms, data tables, filter toolbars).
  * `hooks/`: Custom React hooks encapsulating feature state, mutations, and form logic (`use<Feature>Data.ts`, `use<Feature>Form.ts`).
  * `types/`: Feature-scoped TypeScript interfaces.

### E. Styling & Design System
* **MUI v5 as Primary Component Foundation:** Use `@mui/material` components (`Box`, `Grid`, `Typography`, `Button`, `Card`, `Table`).
* **Tailwind CSS for Layout & Utility Spacing:** Combine Tailwind utilities for layout, flexbox, and grid alignments.
* **Icons:** Use `@iconify/react` with Iconify icon strings (e.g. `bx:bx-check`, `tabler:edit`) instead of large standalone SVG components. Run `npm run build:icons` when icon bundles change.
* **Theme Tokens:** Always read colors and spacing through MUI theme (`sx={{ color: 'text.secondary', p: 4 }}`) or Tailwind tokens rather than hardcoded hex colors.

### F. Client vs. Server Components
* Mark interactive components with `'use client'` at the absolute top of the file when using:
  * React hooks (`useState`, `useEffect`, `useMemo`, `useCallback`)
  * Browser APIs (`localStorage`, `window`, `document`)
  * Event listeners (`onClick`, `onChange`, `onSubmit`)
* Keep outer page wrappers and layouts as **Server Components** where possible to maximize initial load performance and SEO.

### G. Security & Sanitization
* **XSS Prevention:** Any dynamically rendered HTML or user-generated markup must be sanitized with `DOMPurify` before injecting via `dangerouslySetInnerHTML`.
* **Edge Route Guards:** Global route protection, authentication redirects, and security headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security`) are enforced in root `middleware.ts`.
* **Client Guard:** Sensitive views must be wrapped with `<RouteGuard requiredAuth={true}>`.

---

## 🛠️ 3. Step-by-Step Frontend Feature Implementation Protocol

When adding a new frontend feature, view, or dashboard tab:
1. **Define Types:** Add TypeScript interfaces in `src/types/<feature>Types.ts` (or `@menu/components/<feature>/types/`).
2. **Build API Actions:** Create async endpoints in `src/api-actions/<feature>Actions.ts` invoking `api.get / api.post`.
3. **Create Custom Hooks (Optional):** Extract business logic and TanStack Query / React state into `hooks/use<Feature>.ts`.
4. **Build UI Components:** Implement subcomponents and the primary container in `src/@menu/components/<feature>/`.
5. **Wire the Route Page:** Create `src/app/(dashboard)/<route>/page.tsx` exporting metadata and the feature component.
6. **Register in Navigation:** Add the new route to vertical/horizontal navigation menus in `@components/layout/vertical/Navigation` and route access lists.

