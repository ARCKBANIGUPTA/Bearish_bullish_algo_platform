******   Trade Program Algo
****** End of Day Bullish reversal strategy
***** Nifty F&O, Nifty 50, Nifty Midcap select, BankNifty
Entry Strategy 
***Step one
**** L1  Current date candle
Condition one
If
L2<L3 and
L2<L4 and
L2<L5 and 
L2<L6 and 
L1>L2
Then Entry Date = L1
Display Entry Date
Reversal Low price = L2
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy

****Step two
If
L3<L4 and
L3<L5 and
L3<L6 and 
L3<L7 and 
L1>L3
Then Entry Date = L1
Display Entry Date
Reversal Low price = L3
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step three
If
L4<L5 and
L4<L6 and
L4<L7 and 
L4<L8 and 
L1>L4
Then Entry Date = L1
Display Entry Date
Reversal Low price = L4
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step four
If
L5<L6 and
L5<L7 and
L5<L8 and 
L5<L9 and 
L1>L5
Then Entry Date = L1
Display Entry Date
Reversal Low price = L5
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step five
If
L6<L7 and
L6<L8 and
L6<L9 and 
L6<L10 and 
L1>L6
Then Entry Date = L1
Display Entry Date
Reversal Low price = L6
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step six
If
L7<L8 and
L7<L9 and
L7<L10 and 
L7<L11 and 
L1>L7
Then Entry Date = L1
Display Entry Date
Reversal Low price = L7
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step seven
If
L8<L9 and
L8<L10 and
L8<L11 and 
L8<L12 and 
L1>L8
Then Entry Date = L1
Display Entry Date
Reversal Low price = L8
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy
****Step eight
If
L9<L10 and
L9<L11 and
L9<L12 and 
L9<L13 and 
L1>L9
Then Entry Date = L1
Display Entry Date
Reversal Low price = L9
Display Reversal Low price
Entry Price = H1
Display Entry Price
Go to Exit Strategy

**** Exit Strategy
H1>1.1xReversal Low price
End of Program