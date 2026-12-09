// Vendor Compliance: vendor offers checked against the approved MDS, the compliance matrix with
// engineer confirmation / override, and a cross-vendor comparison.
import { useState } from "react";
import { ListChecks } from "lucide-react";
import { useOffers } from "@/api/hooks";
import { PageHeader } from "@/components/PageHeader";
import { QueryState } from "@/components/QueryState";
import { RequireSelection } from "@/components/RequireSelection";
import { Card, CardHeader, EmptyState } from "@/components/ui";
import { ComplianceMatrix } from "./ComplianceMatrix";
import { OffersTable } from "./OffersTable";
import { UploadOfferForm } from "./UploadOfferForm";
import { VendorComparison } from "./VendorComparison";

function ComplianceBody({ equipmentId }: { equipmentId: string }) {
  const query = useOffers(equipmentId);
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <div className="space-y-4">
      <UploadOfferForm equipmentId={equipmentId} onUploaded={setPicked} />
      <QueryState query={query} loadingLabel="Loading offers…">
        {(offers) => {
          const selected =
            offers.find((o) => o.id === picked && o.current_run) ?? offers.find((o) => o.current_run) ?? null;
          return (
            <>
              <Card>
                <CardHeader
                  title="Vendor offers"
                  description="Each offer is pinned to the approved MDS revision that was current when it was added. A run extracts the offer and checks every configured item."
                />
                {offers.length === 0 ? (
                  <EmptyState icon={ListChecks} title="No vendor offers yet">
                    Add an offer above once an MDS revision is approved.
                  </EmptyState>
                ) : (
                  <OffersTable
                    equipmentId={equipmentId}
                    offers={offers}
                    selectedId={selected?.id ?? null}
                    onSelect={setPicked}
                  />
                )}
              </Card>
              {selected && <ComplianceMatrix offerId={selected.id} equipmentId={equipmentId} />}
              <VendorComparison offers={offers} />
            </>
          );
        }}
      </QueryState>
    </div>
  );
}

export function CompliancePage() {
  return (
    <>
      <PageHeader
        title="Vendor Compliance"
        description="Vendor offers checked against the approved MDS. Every result shows its evidence; an engineer confirms or overrides each one."
      />
      <RequireSelection equipment>{({ equipmentId }) => <ComplianceBody equipmentId={equipmentId!} />}</RequireSelection>
    </>
  );
}
