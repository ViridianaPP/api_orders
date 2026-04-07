from decimal import Decimal

from django.db import models


class Order(models.Model):
	class Status(models.TextChoices):
		PENDING = 'PENDIENTE', 'Pendiente'
		PAID = 'PAGADO', 'Pagado'
		SHIPPED = 'ENVIADO', 'Enviado'

	user_id = models.PositiveIntegerField()
	status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
	total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	def __str__(self) -> str:
		return f"Order(id={self.id}, user_id={self.user_id}, status={self.status})"


class OrderItem(models.Model):
	order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
	product_id = models.PositiveIntegerField()
	quantity = models.PositiveIntegerField()
	unit_price = models.DecimalField(max_digits=12, decimal_places=2)

	def __str__(self) -> str:
		return f"OrderItem(order_id={self.order_id}, product_id={self.product_id}, qty={self.quantity})"
