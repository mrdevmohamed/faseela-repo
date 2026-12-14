/* Faseela stub: SMB printer discovery without libsmbclient.
 *
 * Samba is not packaged in Faseela (gnome-control-center treats
 * smbclient as required:false for the same reason), but Budgie
 * Control Center's printers panel hard-requires it. This stub
 * keeps the PpSamba API and reports no SMB devices; CUPS/IPP
 * printer discovery and setup are unaffected. Replace with the
 * upstream pp-samba.c if samba is ever packaged.
 */
#include "pp-samba.h"

#include "config.h"

struct _PpSamba
{
  PpHost parent_instance;
};

G_DEFINE_TYPE (PpSamba, pp_samba, PP_TYPE_HOST);

static void
pp_samba_class_init (PpSambaClass *klass)
{
}

static void
pp_samba_init (PpSamba *samba)
{
}

PpSamba *
pp_samba_new (const gchar *hostname)
{
  return g_object_new (PP_TYPE_SAMBA,
                       "hostname", hostname,
                       NULL);
}

void
pp_samba_set_auth_info (PpSamba     *samba,
                        const gchar *username,
                        const gchar *password)
{
}

void
pp_samba_get_devices_async (PpSamba             *samba,
                            gboolean             auth_if_needed,
                            GCancellable        *cancellable,
                            GAsyncReadyCallback  callback,
                            gpointer             user_data)
{
  GTask *task;

  task = g_task_new (samba, cancellable, callback, user_data);
  g_task_return_pointer (task,
                         g_ptr_array_new_with_free_func (g_object_unref),
                         (GDestroyNotify) g_ptr_array_unref);
  g_object_unref (task);
}

GPtrArray *
pp_samba_get_devices_finish (PpSamba       *samba,
                             GAsyncResult  *result,
                             GError       **error)
{
  return g_task_propagate_pointer (G_TASK (result), error);
}
