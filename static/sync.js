let syncState;
const syncStatus = document.getElementById('sync-status');
const syncMore = document.getElementById('sync-more');
if(!document.querySelector('#refresh[data-check-history]'))document.getElementById('refresh').addEventListener('click',()=>command('check'));
async function updateSync() {
  try {
    const response = await fetch('/api/sync');
    if (!response.ok) throw new Error();
    const previousCount = syncState?.saved;
    const previousDetails = syncState?.details;
    syncState = await response.json();
    const captureChanged = typeof renderCaptureStatus === 'function' && typeof data !== 'undefined' &&
      JSON.stringify(data.lpCapture) !== JSON.stringify(syncState.lpCapture);
    if ((captureChanged || (previousCount !== undefined && (previousCount !== syncState.saved || previousDetails !== syncState.details))) &&
        !document.getElementById('refresh').disabled) load();
    if (syncStatus) {
      const oldest = syncState.oldest ? ` · Oldest: ${new Date(syncState.oldest).toLocaleDateString()}` : '';
      syncStatus.textContent = `${syncState.saved} saved / ${syncState.target} target · ${syncState.details} with advanced details${oldest} · ${syncState.exhausted ? 'End of available history. ' : ''}${syncState.message}`;
      if(document.querySelector('.library-toolbar')) {
        syncStatus.title=syncStatus.textContent;
        const state=syncState.status==='syncing'?'Importing…':syncState.status==='waiting'||syncState.status==='error'?syncState.message:'Manual sync · Refresh to update';
        syncStatus.textContent=`${syncState.saved} games · ${state}${syncState.exhausted?' · All available history imported':''}`;
      }
    }
    if (syncMore) syncMore.disabled = syncState.exhausted;
  } catch { if (syncStatus) syncStatus.textContent = 'Unable to check sync status. Retrying…'; }
}
async function command(action) {
  try {
    const response = await fetch(`/api/sync/${action}`, {method: 'POST'});
    if (!response.ok) throw new Error();
    await updateSync();
  } catch {
    const status = syncStatus || document.getElementById('status');
    if (status) {
      status.hidden = false;
      status.textContent = 'Unable to update sync. Please try again.';
    }
  }
}
syncMore?.addEventListener('click', () => command('more'));
updateSync();
setInterval(updateSync, 4000);
