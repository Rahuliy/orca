import { runningTurnReads } from './federation/sending-bot-turn.test-fixture'

export function fixtureRecordId(value: unknown): string {
  if (
    typeof value !== 'object' ||
    value === null ||
    !('id' in value) ||
    typeof value.id !== 'string'
  ) {
    throw new Error('Native receipt needs an exact record id')
  }
  return value.id
}

export function homeFixtureHost(host: unknown): object {
  if (typeof host !== 'object' || host === null) {
    throw new Error('Missing synthetic native host fixture')
  }
  return host
}

export function setHomeJournalFixture(host: unknown, opener: unknown): void {
  Object.assign(homeFixtureHost(host), { journalReads: runningTurnReads(opener) })
}
