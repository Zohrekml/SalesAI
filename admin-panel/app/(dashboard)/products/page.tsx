import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import ProductsTab from "@/components/settings/ProductsTab";

export default async function ProductsPage() {
  const token = await getSessionToken();
  const res = await apiFetch("/api/products", token);
  const products = await res.json();

  return <ProductsTab initialProducts={products} />;
}
