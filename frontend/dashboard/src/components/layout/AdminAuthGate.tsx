import { Navigate } from "react-router-dom";

export function AdminAuthGate() {
  return <Navigate to="/login" replace />;
}
