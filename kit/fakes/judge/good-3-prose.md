In src/payments/ all amounts are integer cents. Ines explained this on 9 December while we were
adding the refund fee: a float refund once paid out 0.30 too much in Lisbon. It does not apply to
the progress bar or other code in src/ui/, where percentages stay floats.
