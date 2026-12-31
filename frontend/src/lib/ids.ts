const ID = /^[\w-]{1,128}$/

/** IDs come from the page, tab storage or a response. Only a plain ID may reach a URL or browser storage.
 *  Anything else becomes a name that no record has, so the server answers "not found". */
export const safeId = (value: string) => ID.test(value) ? encodeURIComponent(value) : 'invalid'
