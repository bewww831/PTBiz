import {
  LayoutDashboard,
  ShoppingCart,
  FileText,
  RotateCcw,
  Wallet,
  Clock,
  Package,
  Paintbrush,
  Users,
  Contact,
  ChartColumn,
  Percent,
  Settings,
} from "lucide-react";

export const navigation = [
  {
    title: "Workspace",
    items: [
      { title: "Dashboard", path: "/", icon: LayoutDashboard },
      { title: "Sales Orders", path: "/orders", icon: ShoppingCart },
      { title: "Invoices", path: "/invoices", icon: FileText },
      { title: "Returns", path: "/returns", icon: RotateCcw },
      { title: "Receivables", path: "/receivables", icon: Clock },
      { title: "Payments", path: "/payments", icon: Wallet },
      {
  title: "Billing Statements",
  path: "/billing-statements",
  icon: FileText,
},
    ],
  },
  {
    title: "Master Data",
    items: [
      { title: "Products", path: "/products", icon: Package },
      { title: "Services", path: "/services", icon: Paintbrush },
      { title: "Customers", path: "/customers", icon: Users },
      { title: "Salesmen", path: "/salesmen", icon: Contact },
    ],
  },
  {
    title: "Management",
    items: [
      { title: "Reports", path: "/reports", icon: ChartColumn },
      { title: "Commissions", path: "/commissions", icon: Percent },
      { title: "Settings", path: "/settings", icon: Settings },
    ],
  },
];