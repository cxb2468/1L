from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import current_user, login_required
from app.models import db
from app.models.book import Book
from app.models.cart import Cart, CartItem
from app.models.order import Order, OrderItem, GiftOption

orders_bp = Blueprint('orders', __name__)


@orders_bp.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    # 获取用户的购物车
    cart = Cart.query.filter_by(user_id=current_user.id).first()
    
    if not cart or not cart.cart_items:
        flash('购物车为空')
        return redirect(url_for('cart.view_cart'))
    
    cart_items = CartItem.query.filter_by(cart_id=cart.id).all()
    total = sum(item.book.price * item.quantity for item in cart_items)
    
    # 获取礼品选项
    gift_options = GiftOption.query.all()
    
    if request.method == 'POST':
        # 获取表单数据
        billing_address = request.form.get('billing_address')
        shipping_address = request.form.get('shipping_address')
        credit_card_info = request.form.get('credit_card_info')
        gift_wrapping = bool(request.form.get('gift_wrapping'))
        gift_message = request.form.get('gift_message', '')
        
        # 创建订单
        order = Order(
            user_id=current_user.id,
            total_amount=total,
            billing_address=billing_address or current_user.billing_address,
            shipping_address=shipping_address or current_user.shipping_address,
            credit_card_info=credit_card_info or current_user.credit_card_info,
            gift_wrapping=gift_wrapping,
            gift_message=gift_message
        )
        
        db.session.add(order)
        db.session.flush()  # 获取order.id但不提交事务
        
        # 创建订单项目
        for item in cart_items:
            order_item = OrderItem(
                order_id=order.id,
                book_id=item.book_id,
                quantity=item.quantity,
                price=item.book.price
            )
            db.session.add(order_item)
        
        # 清空购物车
        for item in cart_items:
            db.session.delete(item)
        
        db.session.commit()
        
        flash('订单已成功提交')
        return redirect(url_for('orders.order_history'))
    
    return render_template(
        'orders/checkout.html',
        cart_items=cart_items,
        total=total,
        user=current_user,
        gift_options=gift_options
    )


@orders_bp.route('/orders')
@login_required
def order_history():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(
        Order.order_date.desc()
    ).all()
    
    return render_template('orders/history.html', orders=orders)


@orders_bp.route('/order/<int:order_id>')
@login_required
def order_detail(order_id):
    order = Order.query.get_or_404(order_id)
    
    # 确保用户只能查看自己的订单
    if order.user_id != current_user.id:
        flash('无法查看该订单')
        return redirect(url_for('orders.order_history'))
    
    return render_template('orders/detail.html', order=order)


@orders_bp.route('/order/<int:order_id>/reorder')
@login_required
def reorder(order_id):
    order = Order.query.get_or_404(order_id)
    
    # 确保用户只能重新订购自己的订单
    if order.user_id != current_user.id:
        flash('无法重新订购该订单')
        return redirect(url_for('orders.order_history'))
    
    # 获取用户的购物车
    cart = Cart.query.filter_by(user_id=current_user.id).first()
    if not cart:
        cart = Cart(user_id=current_user.id)
        db.session.add(cart)
        db.session.commit()
    
    # 将订单中的项目添加到购物车
    for item in order.order_items:
        # 检查是否已在购物车中
        cart_item = CartItem.query.filter_by(
            cart_id=cart.id,
            book_id=item.book_id
        ).first()
        
        if cart_item:
            # 增加数量
            cart_item.quantity += item.quantity
        else:
            # 添加新项目
            cart_item = CartItem(
                cart_id=cart.id,
                book_id=item.book_id,
                quantity=item.quantity
            )
            db.session.add(cart_item)
    
    db.session.commit()
    flash('订单商品已添加到购物车')
    
    return redirect(url_for('cart.view_cart'))