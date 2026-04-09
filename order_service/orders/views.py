from decimal import Decimal

from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .models import Order, OrderItem
from .serializers import (
	OrderCreateSerializer,
	OrderSerializer,
	OrderStatusUpdateSerializer,
)
from .service_clients import ExternalServiceBadResponse, fetch_product, fetch_user_profile, reduce_stock


class OrderViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
	queryset = Order.objects.all().prefetch_related('items')

	def get_serializer_class(self):
		if self.action == 'create':
			return OrderCreateSerializer
		if self.action == 'status':
			return OrderStatusUpdateSerializer
		return OrderSerializer

	def get_permissions(self):
		# POST /orders/ y GET /orders/<id>/ requieren JWT válido de api-usuarios-autenticacion
		# PATCH /orders/<id>/status/ lo llaman otros microservicios (Equipo 4 y 5), también con JWT
		return [IsAuthenticated()]

	def create(self, request, *args, **kwargs):
		serializer = self.get_serializer(data=request.data)
		serializer.is_valid(raise_exception=True)

		# user_id viene del JWT, no del body
		user_id: int = request.user.id
		products: list[dict] = serializer.validated_data['products']

		# Token raw string para reenviar al Product Service
		auth_token: str | None = request.auth if isinstance(request.auth, str) else None

		profile = fetch_user_profile(user_id)
		if profile is None:
			return Response({'error': 'El usuario no existe.'}, status=status.HTTP_400_BAD_REQUEST)

		validated_items: list[dict] = []
		stock_reduction_items: list[dict[str, int]] = []
		total = Decimal('0.00')

		for product_req in products:
			product_id = int(product_req['product_id'])
			quantity = int(product_req['quantity'])

			product = fetch_product(product_id, auth_token=auth_token)
			if product is None:
				return Response(
					{'error': 'Producto no encontrado.', 'product_id': product_id},
					status=status.HTTP_400_BAD_REQUEST,
				)

			price_key = 'price' if 'price' in product else 'precio' if 'precio' in product else None
			if price_key is None or 'stock' not in product:
				raise ExternalServiceBadResponse(detail={
					'error': 'Product Service no devolvió campos requeridos (price|precio/stock).',
					'product_id': product_id,
					'response': product,
				})

			try:
				unit_price = Decimal(str(product[price_key]))
				current_stock = int(product['stock'])
			except (ValueError, TypeError) as exc:
				raise ExternalServiceBadResponse(detail={
					'error': 'Product Service devolvió tipos inválidos (price|precio/stock).',
					'product_id': product_id,
					'response': product,
				}) from exc

			if current_stock < quantity:
				return Response(
					{
						'error': 'Stock insuficiente.',
						'product_id': product_id,
						'requested': quantity,
						'available': current_stock,
					},
					status=status.HTTP_409_CONFLICT,
				)

			line_total = unit_price * quantity
			total += line_total
			validated_items.append(
				{
					'product_id': product_id,
					'quantity': quantity,
					'unit_price': unit_price,
				}
			)
			stock_reduction_items.append({'id': product_id, 'cantidad': quantity})

		# Reducir stock antes de crear el pedido (evita pedidos huérfanos si falla el inventario)
		reduce_stock(stock_reduction_items, auth_token=auth_token)

		with transaction.atomic():
			order = Order.objects.create(user_id=user_id, total=total, status=Order.Status.PENDING)
			OrderItem.objects.bulk_create(
				[
					OrderItem(
						order=order,
						product_id=item['product_id'],
						quantity=item['quantity'],
						unit_price=item['unit_price'],
					)
					for item in validated_items
				]
			)

		out = OrderSerializer(order)
		return Response(out.data, status=status.HTTP_201_CREATED)

	@action(detail=True, methods=['PATCH'], url_path='status')
	def status(self, request, pk=None):
		order = self.get_object()
		serializer = self.get_serializer(data=request.data)
		serializer.is_valid(raise_exception=True)

		order.status = serializer.validated_data['status']
		order.save(update_fields=['status', 'updated_at'])

		out = OrderSerializer(order)
		return Response(out.data, status=status.HTTP_200_OK)
