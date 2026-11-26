'use client'

import { createContext, useCallback, useEffect, useState } from 'react'
import type { ReactNode } from 'react'

import { useQueryClient } from '@tanstack/react-query'

import {
  fetchCsrfAction,
  fetchMeAction,
  loginUserAction,
  logoutUserAction,
  registerUserAction
} from '@/api-actions/authActions'
import type { AuthCredentialsPayload, UserProfile } from '@/types/authTypes'
import { getCsrfToken } from '@/utils/tokenactions'

interface AuthContextValue {
  user: UserProfile | null
  isLoading: boolean
  isAuthenticated: boolean
  login: (payload: AuthCredentialsPayload) => Promise<UserProfile>
  register: (payload: AuthCredentialsPayload) => Promise<UserProfile>
  logout: () => Promise<void>
  refreshProfile: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue>({
  user: null,
  isLoading: true,
  isAuthenticated: false,
  login: async () => {
    throw new Error('AuthProvider not mounted')
  },
  register: async () => {
    throw new Error('AuthProvider not mounted')
  },
  logout: async () => {},
  refreshProfile: async () => {}
})

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<UserProfile | null>(null)
  const [isLoading, setIsLoading] = useState<boolean>(true)

  const refreshProfile = useCallback(async () => {
    try {
      const profile = await fetchMeAction()
      setUser(profile)
    } catch {
      setUser(null)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!getCsrfToken()) {
      void fetchCsrfAction().catch(() => null)
    }
    void refreshProfile()
  }, [refreshProfile])

  const login = useCallback(async (payload: AuthCredentialsPayload): Promise<UserProfile> => {
    const profile = await loginUserAction(payload)
    setUser(profile)
    return profile
  }, [])

  const register = useCallback(async (payload: AuthCredentialsPayload): Promise<UserProfile> => {
    const profile = await registerUserAction(payload)
    setUser(profile)
    return profile
  }, [])

  const logout = useCallback(async () => {
    try {
      await logoutUserAction()
    } finally {
      setUser(null)
      queryClient.clear()
      if (typeof window !== 'undefined') {
        window.location.href = '/login'
      }
    }
  }, [queryClient])

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
        refreshProfile
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}
