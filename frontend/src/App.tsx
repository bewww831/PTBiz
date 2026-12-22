import {
  BrowserRouter,
  Route,
  Routes,
} from "react-router-dom";

import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";

import AppLayout from "@/components/layout/AppLayout";
import PlaceholderPage from "@/components/shared/PlaceholderPage";
import NotFoundPage from "@/components/shared/NotFoundPage";

import DashboardPage from "@/features/dashboard/DashboardPage";
import ProductsPage from "@/features/products/ProductsPage";

import { navigation } from "@/config/navigation";
import CatalogueSettingsPage from "@/features/settings/CatalogueSettingsPage";
import ServicesPage from "@/features/services/ServicesPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const moduleRoutes = navigation
  .flatMap((group) => group.items)
  .filter(
    (item) =>
      item.path !== "/" &&
      item.path !== "/products" &&
      item.path !== "/settings" &&
      item.path !== "/services",
  );

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppLayout />}>
            <Route
              index
              element={<DashboardPage />}
            />

            <Route
              path="/products"
              element={<ProductsPage />}
            />

            <Route
  path="settings"
  element={<CatalogueSettingsPage />}
/>

<Route
  path="services"
  element={<ServicesPage />}
/>

            {moduleRoutes.map((item) => (
              <Route
                key={item.path}
                path={item.path}
                element={
                  <PlaceholderPage
                    title={item.title}
                  />
                }
              />
            ))}

            <Route
              path="*"
              element={<NotFoundPage />}
            />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}