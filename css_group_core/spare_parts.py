def watch_status(stock_qty, minimum_qty, upcoming_need_qty=0, lead_time_days=0, days_to_service=None):
	"""Is a spare part safe? Compares stock to the minimum and to what the next service needs."""
	for label, value in (("Stock", stock_qty), ("Minimum", minimum_qty), ("Upcoming need", upcoming_need_qty)):
		if value is None or float(value) < 0:
			raise ValueError(f"{label} quantity cannot be negative.")
	stock, minimum, need = float(stock_qty), float(minimum_qty), float(upcoming_need_qty)
	required = max(minimum, need)
	shortage = max(required - stock, 0.0)
	order_by_late = (
		days_to_service is not None and lead_time_days and float(lead_time_days) >= float(days_to_service) and shortage > 0
	)
	if shortage <= 0:
		status = "OK"
	elif order_by_late:
		status = "Order Now"
	else:
		status = "Below Minimum" if stock < minimum else "Needed For Service"
	return {"shortage_qty": shortage, "status": status}
