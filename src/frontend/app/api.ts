import { configureStore } from '@reduxjs/toolkit'
import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react'

export type Dataset = 'lite' | 'full'
export type Dimensions = 2 | 3
type ProjectionRequest = { dataset: Dataset; dimensions: Dimensions }
export type Projection = ProjectionRequest & {
  total: number
  points: Array<{
    category: string
    description: string
    price: number
    coordinates: number[]
  }>
}
type Job = {
  stage: string
  id: string
  state: 'running' | 'failed' | 'interrupted' | 'complete'
  action: 'download' | 'rebuild'
  done: number
  total: number
  error: string | null
}
type Library = {
  dataset: Dataset
  rows: number
  count: number
  index: string
  limit: number
  job: Job | null
}
type Status = { mode: 'demo' | 'modal'; cleanup: boolean }
export type Method = 'specialist' | 'frontier' | 'ensemble'
export type PricingOptions = {
  frontier: boolean
  ensemble: boolean
  dataset: Dataset
  specialist_weight: number
  frontier_weight: number
}
export type Estimate = {
  description: string
  amount: number
  currency: string
  comparables?: { description: string; price: number; category: string }[]
  specialist_amount?: number
  frontier_amount?: number
  specialist_weight?: number
  frontier_weight?: number
}

let authorization = ''
export const signIn = async (user: string, password: string) => {
  const header = 'Basic ' + btoa(user + ':' + password)
  const response = await fetch('/api/admin/status?dataset=lite', {
    headers: { Authorization: header },
    credentials: 'omit',
    cache: 'no-store',
  })
  if (!response.ok)
    throw new Error(
      response.status === 503
        ? 'Admin access is disabled. Configure the backend first.'
        : 'Sign-in failed. Check your username and password.',
    )
  authorization = header
}

const request = fetchBaseQuery({
  baseUrl: location.origin + '/api/',
  credentials: 'omit',
  prepareHeaders: (headers, { endpoint }) => {
    if (
      [
        'library',
        'download',
        'rebuild',
        'projection',
        'feeds',
        'writeFeed',
        'removeFeed',
        'inbox',
        'notify',
        'plan',
        'startPlan',
        'latestPlan',
      ].includes(endpoint)
    ) {
      headers.set('Authorization', authorization)
      headers.set('X-Capstone-Admin', '1')
    }
    return headers
  },
})
export const api = createApi({
  // Drop fetch metadata so Redux actions never contain authorization headers.
  baseQuery: async (args, context, options) => {
    const result = await request(args, context, options)
    return result.error ? { error: result.error } : { data: result.data }
  },
  tagTypes: ['Library', 'Feeds', 'Inbox'],
  endpoints: (build) => ({
    status: build.query<Status, void>({ query: () => 'status' }),
    pricingOptions: build.query<PricingOptions, void>({
      query: () => 'pricing/options',
    }),
    estimate: build.mutation<
      Estimate,
      { method: Method; description: string; cleanup: boolean }
    >({
      query: ({ method, ...body }) => ({
        url: method === 'specialist' ? 'estimate' : 'estimate/' + method,
        method: 'POST',
        body,
      }),
    }),
    library: build.query<Library, Dataset>({
      query: (dataset) => 'admin/status?dataset=' + dataset,
      providesTags: ['Library'],
      keepUnusedDataFor: 0,
    }),
    projection: build.mutation<Projection, ProjectionRequest>({
      query: (body) => ({ url: 'admin/projection', method: 'POST', body }),
    }),
    download: build.mutation<Job, Dataset>({
      query: (dataset) => ({
        url: 'admin/download',
        method: 'POST',
        body: { dataset },
      }),
      invalidatesTags: ['Library'],
    }),
    rebuild: build.mutation<Job, { dataset: Dataset; limit: number }>({
      query: (body) => ({ url: 'admin/rebuild', method: 'POST', body }),
      invalidatesTags: ['Library'],
    }),
  }),
})
export const store = configureStore({
  reducer: { [api.reducerPath]: api.reducer },
  middleware: (get) => get().concat(api.middleware),
  devTools: false,
})
export const signOut = () => {
  authorization = ''
  store.dispatch(api.util.resetApiState())
}
export const {
  useStatusQuery,
  usePricingOptionsQuery,
  useEstimateMutation,
  useLibraryQuery,
  useProjectionMutation,
  useDownloadMutation,
  useRebuildMutation,
} = api
export const useLibraryState = api.endpoints.library.useQueryState
