# Raising commanders

A fort has commander points for each month (`places` in `claudeminions/dominions/fort_types.py`), and each commander costs some (`Kind.place` in `game_tables.py`). Checked by hosting twelve capitals of 2 or 3 points for four months, on version 6.40 on Linux.

- **The queue is served in order.** This month's points go to the first commander until they are paid for, then to the next.
- **Work is kept.** A commander of 4 points in a fort of 2 comes after two months. With 1 and then 2 points in the queue, a fort of 2 raises the first and does half of the second, who comes a month later.
- **Points without work are lost.** After a month with an empty queue, 4 points still took two months in a fort of 2. Nor is one point kept that was left over because nobody stood behind the first commander.
- **Gold is paid when ordering**, all of it, also for somebody who comes two months later. Orders the game refuses are paid back.
- Whoever is done can be used in the month after.

So a fort wastes nothing as long as the work in its queue is at least its points for the month. The last commander may be begun with a single point.
