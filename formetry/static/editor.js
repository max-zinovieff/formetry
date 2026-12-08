const draft = document.querySelector('#draft-form');
const editorial = document.querySelector('.editorial-checks');
const preview = document.querySelector('#full-preview');
let saveTimer;
let editCount = 0;
let savedCount = 0;
let requestCount = 0;

function showStatus(message) {
  document.querySelector('#save-status').textContent = message;
}

draft.addEventListener('input', () => {
  editCount += 1;
  document.querySelector('#seo-preview-title').textContent = draft.elements.seo_title.value || draft.elements.title.value;
  document.querySelector('#seo-preview-description').textContent = draft.elements.seo_description.value || draft.elements.excerpt.value;
  clearTimeout(saveTimer);
  showStatus('Unsaved changes');
  saveTimer = setTimeout(() => {
    if (draft.checkValidity()) htmx.trigger(draft, 'formetry:autosave');
  }, 1600);
});

draft.addEventListener('htmx:beforeRequest', event => {
  if (event.detail.elt !== draft) return;
  requestCount = editCount;
  showStatus('Saving…');
});

draft.addEventListener('htmx:afterRequest', event => {
  if (event.detail.elt !== draft) return;
  if (event.detail.xhr.getResponseHeader('X-Formetry-Saved') === '1') {
    savedCount = requestCount;
    if (savedCount !== editCount) showStatus('Unsaved changes');
  } else if (event.detail.xhr.status === 0) {
    showStatus('Connection lost. Use Save draft to retry.');
  }
});

draft.addEventListener('submit', () => clearTimeout(saveTimer));
function requireSavedDraft(event) {
  if (savedCount === editCount) return;
  event.preventDefault();
  showStatus('Save the current draft before continuing.');
}
editorial.addEventListener('submit', requireSavedDraft);
preview.addEventListener('click', requireSavedDraft);
