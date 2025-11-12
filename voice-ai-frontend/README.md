# Service 3: The Supervisor Dashboard ("The Eyes")

This is a React application that serves as the supervisor dashboard for the AI Voice Agent system. It provides a real-time interface for supervisors to manage pending requests, handle call transfers, and maintain system oversight.

**Technologies:**

- **React 18** with TypeScript for the frontend framework
- **Vite** for fast development and building
- **TanStack Query** for server state management and caching
- **Tailwind CSS** for utility-first styling
- **WebSocket** for real-time presence and status updates
- **JWT Authentication** for secure supervisor access

---

## 1. Local Setup & Running

1.  **Install Dependencies:**
    (This project uses `package.json` with npm/yarn/pnpm).

    ```bash
    npm install
    # or
    yarn install
    # or
    pnpm install
    ```

2.  **Configuration:**
    The API backend URL is hardcoded in `src/config/api.ts`:

    ```typescript
    export const API_BASE_URL = "https://voiceaibackend.onrender.com";
    ```

3.  **Run the Development Server:**

    ```bash
    npm run dev
    # or
    yarn dev
    # or
    pnpm dev
    ```

    The app will start on `http://localhost:5173`. The development server supports hot module replacement.

4.  **Build for Production:**
    ```bash
    npm run build
    # or
    yarn build
    # or
    pnpm build
    ```

---

## 2. Features

### **Authentication & Presence**

- JWT-based supervisor login/signup
- Real-time WebSocket presence tracking
- Automatic reconnection with exponential backoff
- Online/offline status management

### **Request Management**

- **Dashboard (First Page):** Shows only urgent `pending_resolution` requests
- **Past Requests:** Shows ALL requests with ability to answer pending ones
- Smart SMS handling:
  - Sends SMS only for `pending_resolution` (urgent customer queries)
  - Skips SMS for `pending_summary` (internal call documentation)

### **Real-time Updates**

- WebSocket connection for supervisor presence
- Auto-refreshing request lists
- Live status updates and notifications

### **Responsive Design**

- Mobile-friendly interface
- Clean, professional styling with Tailwind CSS
- Accessible components and interactions

---

## 3. Deployment

This application can be deployed as a static site to various platforms:

### **Vercel (Recommended)**

1. Connect your GitHub repository to Vercel
2. Set build command: `npm run build`
3. Set output directory: `dist`
4. Deploy automatically on git push

### **Netlify**

1. Connect repository or drag `dist` folder
2. Build command: `npm run build`
3. Publish directory: `dist`

### **Render (Static Site)**

1. Connect repository
2. Build command: `npm run build`
3. Publish directory: `dist`

### **Manual Deployment**

```bash
npm run build
# Upload contents of 'dist' folder to your web server
```

---

## 4. Architecture

### **Component Structure**

- **`Dashboard`:** Main landing page with urgent requests
- **`PendingTable`:** Real-time table of pending_resolution requests
- **`PastRequests`:** Complete request history with answer capability
- **`AuthPage`:** Login/signup interface
- **`ResolveModal`:** Answer request form with resolution text

### **State Management**

- **TanStack Query** for server state, caching, and background updates
- **React Context** for authentication and WebSocket presence
- **Local Storage** for JWT token persistence

### **API Integration**

- All endpoints use the hardcoded backend URL: `https://voiceaibackend.onrender.com`
- Authenticated requests include JWT tokens
- WebSocket automatically upgrades HTTP to WSS for secure connections

### **Request Flow**

1. **Urgent Requests (`pending_resolution`):**
   - Show on Dashboard for immediate attention
   - Send SMS to customer when resolved
2. **Call Summaries (`pending_summary`):**

   - Show in Past Requests for documentation
   - No SMS sent when resolved (internal use only)

3. **Resolved Requests:**
   - Show in Past Requests for history
   - Display resolution details and resolver info

---

## 5. Development

### **Key Files**

- **`src/config/api.ts`:** API base URL configuration
- **`src/context/AuthContext.tsx`:** Authentication and WebSocket management
- **`src/components/`:** React components
- **`src/utils/api.ts`:** API utilities and auth helpers

### **Environment**

- No environment variables needed - API URL is hardcoded
- Uses Vite for fast development and builds
- TypeScript for type safety and better developer experience

### **Scripts**

```bash
npm run dev          # Start development server
npm run build        # Build for production
npm run preview      # Preview production build locally
npm run lint         # Run ESLint
npm run type-check   # Run TypeScript checks
```

The frontend provides supervisors with a complete, real-time interface to manage the AI voice agent system efficiently and professionally.
