import { VoucherEditor } from "@/components/ledger/voucher-editor";

export default async function VoucherDetailPage({
  params,
}: {
  params: Promise<{ voucherId: string }>;
}) {
  const { voucherId } = await params;
  return <VoucherEditor voucherId={voucherId} />;
}
