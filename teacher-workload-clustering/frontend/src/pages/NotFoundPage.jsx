/**
 * 404 Not Found page.
 */
import React from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../components/ui'

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 text-center px-4">
      <p className="text-7xl font-black text-border">404</p>
      <h1 className="text-2xl font-bold text-primary-dark">Halaman Tidak Ditemukan</h1>
      <p className="text-secondary text-sm">
        Halaman yang Anda cari tidak tersedia atau belum dikembangkan.
      </p>
      <Button as={Link} to="/dashboard" variant="primary">
        Kembali ke Dashboard
      </Button>
    </div>
  )
}
