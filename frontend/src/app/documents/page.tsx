import type { Metadata } from "next";

import { DocumentsView } from "@/components/documents/documents-view";

export const metadata: Metadata = {
  title: "Documents",
  description: "Add your own PDF, Markdown or text files for ConstiChat to search.",
};

export default function DocumentsPage() {
  return <DocumentsView />;
}
