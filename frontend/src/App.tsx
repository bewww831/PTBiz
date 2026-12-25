import AuthGate from "@/features/auth/AuthGate";
import {
  BrowserRouter,
  Navigate,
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
import SettingsPage from "@/features/settings/SettingsPage";
import ServicesPage from "@/features/services/ServicesPage";
import CustomersPage from "@/features/customers/CustomersPage";
import SalesmenPage from "@/features/salesmen/SalesmenPage";
import OrdersPage from "@/features/orders/OrdersPage";
import InvoicesPage from "@/features/invoices/InvoicesPage";
import ReturnsPage from "@/features/returns/ReturnsPage";
import ReceivablesPage from "@/features/receivables/ReceivablesPage";
import PaymentsPage from "@/features/payments/PaymentsPage";
import BillingStatementsPage from "@/features/billing/BillingStatementsPage";
import CommissionsPage from "@/features/commissions/CommissionsPage";
import ReportsPage from "@/features/reports/ReportsPage";
import { navigation } from "@/config/navigation";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

const implementedRoutes = new Set([
  "/",
  "/products",
  "/settings",
  "/services",
  "/customers",
  "/salesmen",
  "/orders",
  "/invoices",
  "/returns",
  "/receivables",
  "/payments",
  "/billing-statements",
  "/commissions",
  "/reports",
]);

const moduleRoutes = navigation
  .flatMap((group) => group.items)
  .filter((item) => !implementedRoutes.has(item.path));

function BusinessApp() {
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
              path="products"
              element={<ProductsPage />}
            />

            <Route
  path="settings"
  element={<SettingsPage />}
/>

            <Route
              path="services"
              element={<ServicesPage />}
            />

            <Route
              path="customers"
              element={<CustomersPage />}
            />

            <Route
              path="salesmen"
              element={<SalesmenPage />}
            />

            <Route
              path="orders"
              element={<OrdersPage />}
            />

            <Route
              path="invoices"
              element={<InvoicesPage />}
            />

            <Route
              path="returns"
              element={<ReturnsPage />}
            />

            <Route
              path="receivables"
              element={<ReceivablesPage />}
            />

            <Route
              path="payments"
              element={<PaymentsPage />}
            />

            <Route
              path="outstanding"
              element={<Navigate to="/receivables" replace />}
            />

            <Route
  path="billing-statements"
  element={<BillingStatementsPage />}
/>

<Route
  path="commissions"
  element={<CommissionsPage />}
/>

<Route path="reports" element={<ReportsPage />} />

            {moduleRoutes.map((item) => (
              <Route
                key={item.path}
                path={item.path}
                element={
                  <PlaceholderPage title={item.title} />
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

function clearBusinessCache() { queryClient.clear(); }

export default function App() {
  return <AuthGate onSessionEnd={clearBusinessCache}><BusinessApp /></AuthGate>;
}
