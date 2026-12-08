import React, { useState } from "react";
import { Ban, CheckCircle2, Eye, KeyRound, LogOut, Pencil, RefreshCw, ShieldCheck, Trash2, UserPlus, UserRound, Users } from "lucide-react";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { Empty, Failed, Page, Pager, Pill, SearchBox, Skeleton, Stats, TableShell, Td, useDebounced, useLoad, useMenu, when } from "../../shared/adminKit";
import { Btn, inputCls } from "../../VirtualTours/tourUi";
import { ConfirmDialog, DetailsDialog, PermissionsDialog, ResetPasswordDialog, StaffForm, TemporaryPassword, api, statusPill } from "./StaffDialogs";

// Admin Roles & Permissions > Staff Accounts. Super Admin only: every call is refused by the server for anyone else.
const COLUMNS = ["Staff ID", "Avatar", "Full Name", "Username", "Email Address", "Mobile Number", "Department", "Role", "Account Status", "Assigned Permissions", "Last Login", "Created Date", "Created By", "Actions"];
const initials = (name) => (String(name || "?").trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();

const StaffAccounts = ({ tabs }) => {
  const [search, setSearch] = useState("");
  const [department, setDepartment] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [dialog, setDialog] = useState(null);
  const [secret, setSecret] = useState(null);
  const debounced = useDebounced(search);
  const query = { search: debounced, department, status, page, page_size: size };
  const { data, loading, error, reload } = useLoad(() => api("list", query), JSON.stringify(query));
  const menu = useMenu();
  const filtered = !!(debounced || department || status);
  const open = (kind, staff) => setDialog({ kind, staff });
  const close = () => setDialog(null);
  const done = (result) => {
    toast.success(result.message);
    close(); reload();
    if (result.temporary_password) setSecret({ username: result.staff.username, password: result.temporary_password });
  };
  const clear = () => { setSearch(""); setDepartment(""); setStatus(""); setPage(1); };
  const actions = (s) => [
    ["View Staff Details", Eye, () => open("details", s)],
    ["Edit Staff", Pencil, () => open("edit", s)],
    ["Manage Permissions", ShieldCheck, () => open("permissions", s)],
    ["Reset Password", KeyRound, () => open("reset", s)],
    s.status === "blocked" ? ["Activate Account", CheckCircle2, () => open("activate", s)] : ["Block Account", Ban, () => open("block", s), true],
    ["Revoke Active Sessions", LogOut, () => open("revoke-sessions", s)],
    ["Delete Staff Account", Trash2, () => open("delete", s), true],
  ];
  const counts = data?.counts;

  return (
    <Page title="Staff Accounts" subtitle="Create Staff Admins and decide exactly what each one can see and do."
      actions={<>
        <Btn tone="light" onClick={reload}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn>
        <Btn onClick={() => open("create", null)} disabled={!data}><UserPlus size={16} />Add Staff Admin</Btn>
      </>}>
      <ToastContainer position="top-right" autoClose={4000} />
      {tabs}
      <Stats active={status || "total"} onPick={(k) => { setStatus(k === "total" ? "" : k); setPage(1); }} cards={[
        ["total", "Total Staff", counts?.total, Users, "bg-purple-100 text-[#6d1fc9]"],
        ["active", "Active Staff", counts?.active, CheckCircle2, "bg-green-100 text-green-700"],
        ["blocked", "Blocked Staff", counts?.blocked, Ban, "bg-red-100 text-red-700"],
      ]} />
      <div className="grid grid-cols-1 gap-2 p-3 mb-3 bg-white border shadow-sm sm:grid-cols-2 lg:grid-cols-5 rounded-2xl border-[#E2E8F0]">
        <SearchBox className="sm:col-span-2" label="Search staff" placeholder="Search name, username, e-mail, mobile or Staff ID" value={search} onChange={(v) => { setSearch(v); setPage(1); }} />
        <select aria-label="Department" className={inputCls} value={department} onChange={(e) => { setDepartment(e.target.value); setPage(1); }}>
          <option value="">All departments</option>{(data?.departments || []).map((d) => <option key={d}>{d}</option>)}
        </select>
        <select aria-label="Status" className={inputCls} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option><option value="active">Active</option><option value="blocked">Blocked</option>
        </select>
        <Btn tone="light" disabled={!filtered} onClick={clear}>Clear Filters</Btn>
      </div>

      {error ? <Failed error={error} onRetry={reload} />
        : !data ? <Skeleton />
          : data.staff.length === 0 ? (
            <Empty icon={UserRound} title={filtered ? "No staff account matches" : "No staff accounts yet"} text={filtered ? "Try another search or clear the filters." : "Add a Staff Admin to share the work without sharing the Super Admin login."}>
              {filtered ? <Btn tone="light" onClick={clear}>Clear Filters</Btn> : <Btn onClick={() => open("create", null)}><UserPlus size={15} />Add Staff Admin</Btn>}
            </Empty>
          ) : (
            <>
              <TableShell columns={COLUMNS} minWidth={1500}>
                {data.staff.map((s) => (
                  <tr key={s.id} data-testid={`staff-${s.username}`} className="group hover:bg-[#faf6ff]">
                    <Td className="whitespace-nowrap"><button type="button" onClick={() => open("details", s)} className="p-0 font-bold bg-transparent border-0 text-[#6d1fc9] hover:underline">{s.staff_id}</button></Td>
                    <Td><span aria-hidden="true" className="flex items-center justify-center w-9 h-9 text-xs font-bold text-white rounded-full bg-gradient-to-br from-[#8B2CF5] to-[#201D4D]">{initials(s.full_name)}</span></Td>
                    <Td className="font-semibold text-[#172033]">{s.full_name}<div className="text-[11px] font-normal text-[#64748B]">{s.designation}</div></Td>
                    <Td>{s.username}</Td>
                    <Td className="break-all">{s.email || "—"}</Td>
                    <Td className="whitespace-nowrap">{s.mobile || "—"}</Td>
                    <Td>{s.department || "—"}</Td>
                    <Td><Pill tone="blue">{s.role}</Pill></Td>
                    <Td>{statusPill(s.status)}{s.must_change_password && <div className="mt-1"><Pill tone="amber">Password change due</Pill></div>}</Td>
                    <Td>
                      <button type="button" onClick={() => open("permissions", s)} title={s.permission_modules.join(", ") || "No permissions"} className="p-0 text-left bg-transparent border-0">
                        {s.permission_count ? <Pill tone="purple">{s.permission_count} in {s.permission_modules.length} module{s.permission_modules.length === 1 ? "" : "s"}</Pill> : <Pill tone="orange">None</Pill>}
                      </button>
                    </Td>
                    <Td className="whitespace-nowrap">{s.last_login ? when(s.last_login) : "Never"}</Td>
                    <Td className="whitespace-nowrap">{when(s.created_at, false)}</Td>
                    <Td>{s.created_by || "—"}</Td>
                    <Td actions>{menu.dots(s.username, actions(s))}</Td>
                  </tr>
                ))}
              </TableShell>
              <Pager meta={data} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />
            </>
          )}
      {menu.node}

      {(dialog?.kind === "create" || dialog?.kind === "edit") && <StaffForm staff={dialog.kind === "edit" ? dialog.staff : null} choices={data?.department_choices || []} onClose={close} onDone={done} />}
      {dialog?.kind === "details" && <DetailsDialog staff={dialog.staff} onClose={close} onAct={open} />}
      {dialog?.kind === "permissions" && <PermissionsDialog staff={dialog.staff} onClose={close} onDone={done} />}
      {dialog?.kind === "reset" && <ResetPasswordDialog staff={dialog.staff} onClose={close} onDone={done} />}
      {["activate", "block", "revoke-sessions", "delete"].includes(dialog?.kind) && <ConfirmDialog kind={dialog.kind} staff={dialog.staff} onClose={close} onDone={done} />}
      {secret && <TemporaryPassword {...secret} onClose={() => setSecret(null)} />}
    </Page>
  );
};

export default StaffAccounts;
