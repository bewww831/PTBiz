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
  MapPin,
  ChartColumn,
  Percent,
  Settings,
} from "lucide-react"

export const navigation = [
  {
    title: "Workspace",
    items: [
      { title: "Dashboard", path: "/", icon: LayoutDashboard },
      { title: "Sales Orders", path: "/orders", icon: ShoppingCart },
      { title: "Invoices", path: "/invoices", icon: FileText },
      { title: "Returns", path: "/returns", icon: RotateCcw },
      { title: "Payments", path: "/payments", icon: Wallet },
      { title: "Outstanding", path: "/outstanding", icon: Clock },
    ],
  },
  {
    title: "Master Data",
    items: [
      { title: "Products", path: "/products", icon: Package },
      { title: "Services", path: "/services", icon: Paintbrush },
      { title: "Customers", path: "/customers", icon: Users },
      { title: "Salesmen", path: "/salesmen", icon: Contact },
      { title: "Territories", path: "/territories", icon: MapPin },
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
]