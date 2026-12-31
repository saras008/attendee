"use client";

import { UserCog } from "lucide-react";

import { PhotoPolicy } from "@/components/settings/photo-policy";
import { PhotoPrivacy } from "@/components/settings/photo-privacy";
import { PrivacyRegister } from "@/components/settings/privacy-register";
import { PageHeader } from "@/components/shared/page-header";
import { UserManagement } from "@/components/settings/user-management";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

export default function SettingsPage() {
  return (
    <div className="space-y-5">
      <PageHeader compact title="Akun & Hak Akses" description="Kelola akun login karyawan, peran, dan status aksesnya." />
      <Tabs defaultValue="users">
        <TabsList className="border-slate-200 pb-2">
          <TabsTrigger value="users" className="inline-flex items-center gap-2 rounded-lg border-0 bg-indigo-100 px-3 text-indigo-900"><UserCog aria-hidden="true" className="size-4" /> Manajemen Pengguna</TabsTrigger>
          <TabsTrigger value="photos">Watermark &amp; Bukti Foto</TabsTrigger>
        </TabsList>
        <TabsContent value="photos"><PrivacyRegister /><PhotoPolicy /><PhotoPrivacy /></TabsContent>
        <TabsContent value="users">
          <UserManagement />
        </TabsContent>
      </Tabs>
    </div>
  );
}
