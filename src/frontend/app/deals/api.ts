import { api } from '../api'

export type Feed = {
  id: number
  category: string
  url: string
  enabled: boolean
}
export type Deal = {
  source_id: string
  category: string
  title: string
  description: string
  cents: number
  url: string
}
type Scan = {
  scan_id: string
  deals: Deal[]
  failed_feeds: number
  skipped_links: number
  feeds_checked: number
  feeds_total: number
  next_offset: number | null
}
type Recent = {
  scan_id: string
  deal: Deal
  state: 'pending' | 'accepted' | 'unconfirmed' | null
}

export const failure = (error: unknown) => {
  if (error && typeof error === 'object' && 'data' in error) {
    const detail = (error.data as { detail?: unknown })?.detail
    if (typeof detail === 'string') return detail
  }
  return 'Request failed. Check your connection and configuration.'
}

const deals = api.injectEndpoints({
  endpoints: (build) => ({
    categories: build.query<{ available: boolean; categories: string[] }, void>(
      { query: () => 'deals/categories', providesTags: ['Feeds'] },
    ),
    scan: build.mutation<Scan, { categories: string[]; offset: number }>({
      query: (body) => ({
        url: 'deals/scan',
        method: 'POST',
        headers: { 'X-Capstone-Scan': '1' },
        body,
      }),
      invalidatesTags: ['Inbox'],
    }),
    feeds: build.query<Feed[], void>({
      query: () => 'admin/feeds',
      providesTags: ['Feeds'],
    }),
    writeFeed: build.mutation<Feed, Omit<Feed, 'id'> & { id?: number }>({
      query: ({ id, ...body }) => ({
        url: id ? 'admin/feeds/' + id : 'admin/feeds',
        method: id ? 'PUT' : 'POST',
        body,
      }),
      invalidatesTags: ['Feeds'],
    }),
    removeFeed: build.mutation<void, number>({
      query: (id) => ({ url: 'admin/feeds/' + id, method: 'DELETE' }),
      invalidatesTags: ['Feeds'],
    }),
    inbox: build.query<{ available: boolean; items: Recent[] }, void>({
      query: () => 'admin/deals',
      providesTags: ['Inbox'],
      keepUnusedDataFor: 0,
    }),
    notify: build.mutation<
      { accepted: true },
      { scan_id: string; source_id: string }
    >({
      query: (body) => ({ url: 'admin/deals/notify', method: 'POST', body }),
      invalidatesTags: ['Inbox'],
    }),
  }),
})
export const {
  useCategoriesQuery,
  useScanMutation,
  useFeedsQuery,
  useWriteFeedMutation,
  useRemoveFeedMutation,
  useInboxQuery,
  useNotifyMutation,
} = deals
