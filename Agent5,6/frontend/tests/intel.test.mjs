import test from 'node:test'
import assert from 'node:assert/strict'
import { simulateScore, clampScore, computePropagation } from './_intel_bundle.mjs'

const KEYS = ['financial_risk', 'legal_regulatory_risk', 'reputation_risk', 'operational_risk', 'transaction_risk', 'cyber_network_risk']
const EQ = Object.fromEntries(KEYS.map((k) => [k, 1 / 6]))
const W = { financial_risk: 0.4, legal_regulatory_risk: 0.1, reputation_risk: 0.1, operational_risk: 0.1, transaction_risk: 0.2, cyber_network_risk: 0.1 }
const all = (v) => Object.fromEntries(KEYS.map((k) => [k, v]))

test('equal weights, equal scores -> same score', () => {
  const r = simulateScore(all(50), EQ)
  assert.equal(r.score, 50)
  assert.equal(r.completeness, 'COMPLETE')
})

test('weighted sum mirrors corporate_risk_v1 formula', () => {
  const scores = { financial_risk: 80, legal_regulatory_risk: 20, reputation_risk: 50, operational_risk: 10, transaction_risk: 30, cyber_network_risk: 60 }
  assert.equal(simulateScore(scores, W).score, 52)
})

test('demo scores with equal weights -> 57.67', () => {
  const scores = { financial_risk: 62, legal_regulatory_risk: 74, reputation_risk: 41, operational_risk: 28, transaction_risk: 55, cyber_network_risk: 86 }
  assert.equal(simulateScore(scores, EQ).score, 57.67)
})

test('missing dimension is excluded and weights renormalized (not zero)', () => {
  const scores = { ...all(80), operational_risk: null }
  const r = simulateScore(scores, EQ)
  assert.equal(r.completeness, 'PARTIAL')
  assert.equal(r.score, 80)
  const op = r.dimensions.find((d) => d.id === 'operational_risk')
  assert.equal(op.score, null)
  assert.equal(op.contribution, null)
  const fin = r.dimensions.find((d) => d.id === 'financial_risk')
  assert.ok(Math.abs(fin.effectiveWeight - 0.2) < 1e-9)
  assert.ok(Math.abs(r.weightCoverage - Math.round((5 / 6) * 1e6) / 1e6) < 1e-12)
})

test('all missing -> EMPTY, score null', () => {
  const r = simulateScore(all(null), EQ)
  assert.equal(r.score, null)
  assert.equal(r.completeness, 'EMPTY')
  assert.equal(r.weightCoverage, 0)
})

test('clampScore bounds', () => {
  assert.equal(clampScore(120), 100)
  assert.equal(clampScore(-5), 0)
  assert.equal(clampScore(50.26), 50.3)
})

test('propagation: none when all scores missing', () => {
  assert.deepEqual(computePropagation(all(null)), [])
})

test('propagation: INFERRED, strength formula, sorted, no repeated nodes', () => {
  const scores = { ...all(null), cyber_network_risk: 86 }
  const paths = computePropagation(scores)
  assert.ok(paths.length > 0)
  assert.ok(paths.every((p) => p.status === 'INFERRED'))
  for (let i = 1; i < paths.length; i++) assert.ok(paths[i - 1].strength >= paths[i].strength)
  const direct = paths.find((p) => p.nodes.join('>') === 'cyber_network_risk>reputation_risk')
  assert.ok(direct)
  assert.ok(Math.abs(direct.strength - 0.688) < 1e-6)
  const twoHop = paths.find((p) => p.nodes.join('>') === 'cyber_network_risk>reputation_risk>transaction_risk')
  assert.ok(twoHop)
  assert.ok(Math.abs(twoHop.strength - Math.round(0.86 * 0.8 * 0.55 * 1000) / 1000) < 1e-9)
  assert.ok(paths.every((p) => new Set(p.nodes).size === p.nodes.length))
  assert.ok(paths.every((p) => p.strength >= 0 && p.strength <= 1))
  assert.ok(paths.every((p) => p.nodes.length <= 3))
})
