import {
  BrowserRouter,
  Routes,
  Route,
} from "react-router-dom"

import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query"

import AppLayout from "@/components/layout/AppLayout"
import DashboardPage from "@/features/dashboard/DashboardPage"
import PlaceholderPage from "@/components/shared/PlaceholderPage"
import NotFoundPage from "@/components/shared/NotFoundPage"

import { navigation } from "@/config/navigation"

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
})

const moduleRoutes = navigation
  .flatMap((group) => group.items)
  .filter((item) => item.path !== "/")

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>

      <BrowserRouter>
        <Routes>

          <Route element={<AppLayout />}>

            {/* Dashboard */}
            <Route index element={<DashboardPage />} />

            {/* Business modules */}
            {moduleRoutes.map((item) => (
              <Route
                key={item.path}
                path={item.path}
                element={
                  <PlaceholderPage title={item.title} />
                }
              />
            ))}

            {/* Invalid URLs */}
            <Route path="*" element={<NotFoundPage />} />

          </Route>

        </Routes>
      </BrowserRouter>

    </QueryClientProvider>
  )
}