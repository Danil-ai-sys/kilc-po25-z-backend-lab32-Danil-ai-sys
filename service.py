# Your service. Copy one row of the table in README.md. The tests read this file.

ITEMS = "lots"        # the main thing, as in the address: "lots" for /lots
ACTIONS = "bids"      # what people do to it: "bids" for /lots/{id}/bids
ACTION = "bid"        # one action: "bid", the "type" of its WebSocket event

NEW_ITEM = {"title": "Old bike", "start_price": 5000}   # a body for POST /lots
CHANGE_ITEM = {"title": "Red bike"}                      # a body for PATCH /lots/{id}
NEW_ACTION = {"amount": 6000}                            # a body for POST /lots/{id}/bids
BAD_ACTION = {"amount": -5}                              # a body that must get 422
