import { useCallback } from "react";
import { useNavAccess } from "../../NavAccess";

// Which row / bulk actions of the Property and Project lists the signed-in account may use (the server checks each call again).
const VIEWING = ["view", "preview", "enquiries", "activity", "builder"];

export const useListingActions = (kind) => {
  const { allow, isSuper } = useNavAccess();
  const approvals = kind === "properties" ? "property_approvals" : "project_approvals";
  const may = useCallback((action) => {
    if (VIEWING.includes(action)) return true;
    if (action === "approve" || action === "reject") return allow(`${approvals}.${action}`);
    if (action === "reopen") return allow(`${approvals}.approve`, `${approvals}.reject`);
    if (action === "delete" || action === "restore") return allow(`${kind}.delete`);
    return allow(`${kind}.edit`);
  }, [allow, approvals, kind]);
  const seesAll = allow(`${kind}.view`); // without it (approvals only) just the pending and rejected listings can be listed
  return { may, seesAll, isSuper, canCreate: allow(`${kind}.create`), canExport: allow(`${kind}.export`), amenities: allow("amenities.view") };
};
