'use client'

import Button from '@mui/material/Button'
import Dialog from '@mui/material/Dialog'
import DialogActions from '@mui/material/DialogActions'
import DialogContent from '@mui/material/DialogContent'
import DialogContentText from '@mui/material/DialogContentText'
import DialogTitle from '@mui/material/DialogTitle'

import { extractApiErrorMessage } from '@/api/api'
import { useToast } from '@core/hooks/useToast'
import { useLinkMutations } from '@menu/components/links/hooks/useLinks'
import type { ShortUrlItem } from '@menu/components/links/types/linkTypes'

interface DeleteLinkDialogProps {
  link: ShortUrlItem | null
  onClose: () => void
}

export default function DeleteLinkDialog({ link, onClose }: DeleteLinkDialogProps) {
  const { showToast } = useToast()
  const { deleteMutation } = useLinkMutations()

  const handleConfirm = async () => {
    if (!link) return
    try {
      await deleteMutation.mutateAsync(link.id)
      showToast('Short link deleted.', 'success')
      onClose()
    } catch (err) {
      showToast(extractApiErrorMessage(err, 'Failed to delete link.'), 'error')
    }
  }

  return (
    <Dialog open={Boolean(link)} onClose={onClose} maxWidth='xs' fullWidth>
      <DialogTitle>Delete Short Link?</DialogTitle>
      <DialogContent>
        <DialogContentText>
          This disables <strong className='font-mono'>/{link?.short_code}</strong> immediately so
          visitors can no longer use it.
        </DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} color='inherit' disabled={deleteMutation.isPending}>
          Cancel
        </Button>
        <Button
          onClick={() => void handleConfirm()}
          color='error'
          variant='contained'
          disabled={deleteMutation.isPending}
        >
          {deleteMutation.isPending ? 'Deleting...' : 'Delete'}
        </Button>
      </DialogActions>
    </Dialog>
  )
}
